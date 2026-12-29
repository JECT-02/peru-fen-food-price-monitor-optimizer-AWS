import datetime
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import boto3
import pyodbc

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.sisap_core import parsear_tabla


def conexion_sql():
    cadena = (
        f"DRIVER={{{os.environ['DB_DRIVER']}}};"
        f"SERVER={os.environ['DB_SERVER']};"
        f"DATABASE={os.environ['DB_DATABASE']};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;Encrypt=no;"
    )
    return pyodbc.connect(cadena, timeout=10)


def subir_sisap(s3, bucket):
    cn = conexion_sql()
    cur = cn.cursor()
    cur.execute(
        "SELECT p.fecha_dato, MIN(c.consulta_id) "
        "FROM precio_mayorista p "
        "JOIN consulta_bronze c ON c.consulta_id = p.consulta_id "
        "WHERE c.fuente = 'MIDAGRI' AND c.cadena = 'sisap-15011501' "
        "AND c.codigo_http = 200 AND c.respuesta_cruda IS NOT NULL "
        "GROUP BY p.fecha_dato ORDER BY p.fecha_dato"
    )
    fechas = cur.fetchall()
    llaves = []
    for fecha_dato, consulta_id in fechas:
        cur.execute(
            "SELECT respuesta_cruda FROM consulta_bronze "
            "WHERE consulta_id = ?", consulta_id)
        fila = cur.fetchone()
        if not fila or not fila[0]:
            continue
        html = fila[0]
        if not parsear_tabla(html):
            continue
        contenido = html.encode("utf-8")
        fecha_ingesta = fecha_dato + datetime.timedelta(days=1)
        clave = (
            f"bronze/sisap-15011501/year={fecha_ingesta.year}/"
            f"month={fecha_ingesta.month:02d}/day={fecha_ingesta.day:02d}/"
            f"hour=10/mayorista-{fecha_dato:%d-%m-%Y}-100000.html"
        )
        s3.put_object(
            Bucket=bucket,
            Key=clave,
            Body=contenido,
            ContentType="text/html",
            Metadata={
                "source": "sisap",
                "market": "15011501",
                "query-date": fecha_dato.strftime("%d/%m/%Y"),
                "status": "200",
                "hash": hashlib.sha256(contenido).hexdigest(),
                "ingested-at": f"{fecha_ingesta.isoformat()}T10:00:00Z",
            },
        )
        llaves.append(clave)
    cn.close()
    return llaves, len(fechas)


def subir_vtex(s3, bucket):
    cn = conexion_sql()
    cur = cn.cursor()
    cur.execute(
        "SELECT consulta_id, cadena, termino_busqueda, fecha_hora_utc, "
        "codigo_http, respuesta_cruda FROM consulta_bronze "
        "WHERE fuente = 'VTEX' AND cadena IN ('plazavea','wong','metro') "
        "AND codigo_http IN (200, 206) AND respuesta_cruda IS NOT NULL "
        "ORDER BY fecha_hora_utc, consulta_id"
    )
    llaves = []
    for consulta_id, cadena, termino, fecha, codigo, cuerpo in cur.fetchall():
        contenido = cuerpo.encode("utf-8")
        termino_archivo = str(termino or "consulta").replace(" ", "-")
        clave = (
            f"bronze/vtex-{cadena}/year={fecha.year}/month={fecha.month:02d}/"
            f"day={fecha.day:02d}/hour={fecha.hour:02d}/"
            f"{termino_archivo}-{fecha:%H%M%S}-{consulta_id}.json"
        )
        s3.put_object(
            Bucket=bucket,
            Key=clave,
            Body=contenido,
            ContentType="application/json",
            Metadata={
                "source": "vtex",
                "store": cadena,
                "term": str(termino or ""),
                "status": str(codigo),
                "hash": hashlib.sha256(contenido).hexdigest(),
                "ingested-at": fecha.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )
        llaves.append(clave)
    cn.close()
    return llaves


def invocar_silver(lam, llaves):
    lote = 80
    total = {"validos": 0, "cuarentena": 0}
    for inicio in range(0, len(llaves), lote):
        carga = json.dumps({
            "llaves": llaves[inicio:inicio + lote],
            "historico": True,
        }).encode()
        respuesta = lam.invoke(
            FunctionName="fen-monitor-prod-silver",
            InvocationType="RequestResponse",
            Payload=carga,
        )
        cuerpo = respuesta["Payload"].read().decode("utf-8", errors="replace")
        if respuesta.get("FunctionError"):
            raise RuntimeError(cuerpo[:2000])
        datos = json.loads(cuerpo)
        total["validos"] += int(datos.get("validos", 0))
        total["cuarentena"] += int(datos.get("cuarentena", 0))
        print(json.dumps({"evento": "silver_lote", "desde": inicio,
                          "hasta": min(inicio + lote, len(llaves)),
                          "resultado": datos}), flush=True)
    return total


def ejecutar_athena(athena, sql, workgroup, database):
    inicio = athena.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": database},
        WorkGroup=workgroup,
    )["QueryExecutionId"]
    while True:
        estado = athena.get_query_execution(
            QueryExecutionId=inicio)["QueryExecution"]["Status"]
        if estado["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(2)
    if estado["State"] != "SUCCEEDED":
        raise RuntimeError(f"Athena {estado['State']}: {estado.get('StateChangeReason')}")
    return inicio


def filas_athena(athena, sql, workgroup, database):
    consulta_id = ejecutar_athena(athena, sql, workgroup, database)
    filas = []
    siguiente = None
    while True:
        argumentos = {"QueryExecutionId": consulta_id}
        if siguiente:
            argumentos["NextToken"] = siguiente
        datos = athena.get_query_results(**argumentos)["ResultSet"]
        for fila in datos["Rows"][1:]:
            filas.append([dato.get("VarCharValue", "") for dato in fila["Data"]])
        siguiente = datos.get("NextToken")
        if not siguiente:
            return filas


def sql_merge_por_mes(nombre, anio, mes):
    texto = (RAIZ / "sql" / nombre).read_text(encoding="utf-8")
    patron = re.compile(
        r"WHERE year = CAST\(year\(current_date\) AS varchar\)\s*"
        r"AND month = lpad\(CAST\(month\(current_date\) AS varchar\), 2, '0'\)\s*"
        r"AND day = lpad\(CAST\(day\(current_date\) AS varchar\), 2, '0'\)"
    )
    reemplazo = f"WHERE year = '{anio}' AND month = '{mes:02d}'"
    resultado, cambios = patron.subn(reemplazo, texto)
    if cambios != 1:
        raise RuntimeError(f"{nombre}: no se pudo filtrar por mes")
    return resultado


def merge_historico_por_mes(athena, nombre, staging, workgroup, database):
    meses = filas_athena(
        athena, f"SELECT DISTINCT year, month FROM {staging} ORDER BY 1, 2",
        workgroup, database)
    for anio, mes in meses:
        ejecutar_athena(
            athena, sql_merge_por_mes(nombre, anio, int(mes)),
            workgroup, database)
        print(json.dumps({"evento": "merge_historico", "sql": nombre,
                          "year": anio, "month": mes}), flush=True)


def main():
    region = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
    s3 = boto3.client("s3", region_name=region)
    lam = boto3.client("lambda", region_name=region,
                       config=boto3.session.Config(read_timeout=900))
    athena = boto3.client("athena", region_name=region)
    bucket = os.environ["BRONZE_BUCKET"]
    workgroup = "fen-monitor-prod"
    database = "fen-monitor_prod_lakehouse"
    llaves_sisap, total_fechas = subir_sisap(s3, bucket)
    print(json.dumps({"sisap_fechas": total_fechas,
                      "sisap_llaves": len(llaves_sisap)}), flush=True)
    llaves_vtex = subir_vtex(s3, bucket)
    print(json.dumps({"vtex_llaves": len(llaves_vtex)}), flush=True)
    resultado = invocar_silver(lam, llaves_sisap + llaves_vtex)
    print(json.dumps({"silver_historico": resultado}), flush=True)
    for tabla in ("staging_precios", "staging_mayorista"):
        ejecutar_athena(athena, f"MSCK REPAIR TABLE {tabla}", workgroup, database)
    merge_historico_por_mes(athena, "silver_merge.sql", "staging_precios",
                            workgroup, database)
    merge_historico_por_mes(
        athena, "silver_merge_mayorista.sql", "staging_mayorista",
        workgroup, database)
    ejecutar_athena(athena,
                    (RAIZ / "sql" / "mapeo_mayorista.sql").read_text(encoding="utf-8"),
                    workgroup, database)
    ssm = boto3.client("ssm", region_name=region)
    factor_presentacion = ssm.get_parameter(
        Name="/fen-monitor/prod/BRECHA_FACTOR_PRESENTACION")["Parameter"]["Value"]
    factor_margen = ssm.get_parameter(
        Name="/fen-monitor/prod/BRECHA_FACTOR_MARGEN")["Parameter"]["Value"]
    gold = (RAIZ / "sql" / "gold.sql").read_text(encoding="utf-8")
    gold = gold.replace("${factor_presentacion}", factor_presentacion)
    gold = gold.replace("${factor_margen}", factor_margen)
    ejecutar_athena(athena, gold, workgroup, database)
    consulta_id = ejecutar_athena(
        athena, (RAIZ / "sql" / "carga_dynamodb.sql").read_text(encoding="utf-8"),
        workgroup, database)
    lam.invoke(
        FunctionName="fen-monitor-prod-dynamodb-loader",
        InvocationType="RequestResponse",
        Payload=json.dumps({
            "tabla": "fen-monitor-prod-serving",
            "query_execution_id": consulta_id,
        }).encode(),
    )
    print(json.dumps({"historico": "completo"}), flush=True)


if __name__ == "__main__":
    main()
