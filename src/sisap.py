import hashlib
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo
from pathlib import Path

import httpx
from dotenv import load_dotenv

from src.db import conectar, requerir
from src.sisap_core import construir_cuerpo, parsear_tabla

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

LIMA = ZoneInfo("America/Lima")


def cabeceras_sisap() -> dict:
    return {
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": requerir("INGESTA_USER_AGENT"),
        "Referer": "http://sistemas.midagri.gob.pe/sisap/portal2/mayorista/",
    }


def registrar_bronze(cn, mercado, fecha_texto, respuesta, intento, error) -> int:
    ahora_lima = datetime.now(LIMA)
    contenido = respuesta.content if respuesta is not None else b""
    codigo = respuesta.status_code if respuesta is not None else None
    crudo = contenido.decode("iso-8859-1", errors="replace") if respuesta is not None else None
    cursor = cn.cursor()
    cursor.execute(
        "INSERT INTO dbo.consulta_bronze "
        "(fuente, cadena, url_consulta, termino_busqueda, fecha_hora_consulta, "
        "fecha_hora_utc, duracion_ms, codigo_http, intento, hash_sha256, tamano_bytes, "
        "mensaje_error, respuesta_cruda, archivo_binario) "
        "OUTPUT INSERTED.consulta_id VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        "MIDAGRI", f"sisap-{mercado}", requerir("SISAP_URL"), f"mayorista-dia-{fecha_texto}",
        ahora_lima.replace(tzinfo=None), datetime.now(timezone.utc).replace(tzinfo=None),
        0, codigo, intento, hashlib.sha256(contenido).hexdigest(),
        len(contenido), error, crudo, None,
    )
    return cursor.fetchval()


def registrar_precios(cn, consulta_id, mercado, fecha_dato, registros) -> int:
    cursor = cn.cursor()
    total = 0
    for registro in registros:
        cursor.execute(
            "INSERT INTO dbo.precio_mayorista "
            "(consulta_id, producto_sisap, variedad, mercado, fecha_dato, "
            "precio_min, precio_prom, precio_max, unidad_base) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            consulta_id, registro["producto_sisap"], registro["variedad"],
            mercado, fecha_dato, registro["min"], registro["prom"],
            registro["max"], "S/ por kg, lt o unid segun producto",
        )
        total += 1
    return total


def consultar(cliente, mercado, fecha_texto) -> dict:
    reintentos = int(requerir("INGESTA_REINTENTOS"))
    tiempo = float(requerir("INGESTA_TIMEOUT"))
    respuesta = None
    error = None
    for intento in range(1, reintentos + 1):
        try:
            respuesta = cliente.post(
                requerir("SISAP_URL"),
                content=construir_cuerpo(mercado, fecha_texto),
                headers=cabeceras_sisap(),
                timeout=tiempo,
            )
            if respuesta.status_code == 200:
                error = None
                break
            error = f"codigo_http={respuesta.status_code}"
        except httpx.HTTPError as excepcion:
            error = str(excepcion)
        time.sleep(2 ** intento)
    return {"respuesta": respuesta, "error": error}


def fechas_consultadas(cn, mercado) -> set:
    cursor = cn.cursor()
    cursor.execute(
        "SELECT termino_busqueda FROM dbo.consulta_bronze "
        "WHERE fuente='MIDAGRI' AND cadena=? AND codigo_http=200 "
        "AND mensaje_error IS NULL",
        f"sisap-{mercado}",
    )
    fechas = set()
    for fila in cursor.fetchall():
        coincidencia = re.fullmatch(r"mayorista-dia-(\d{2}/\d{2}/\d{4})", fila[0] or "")
        if coincidencia:
            dia, mes, anio = coincidencia.group(1).split("/")
            fechas.add(date(int(anio), int(mes), int(dia)))
    return fechas


def rango_backfill(dias: int) -> list:
    hoy = datetime.now(LIMA).date()
    inicio = hoy - timedelta(days=dias)
    return [inicio + timedelta(offset) for offset in range(dias)]


def pausa() -> None:
    minimo = float(requerir("INGESTA_JITTER_MIN"))
    maximo = float(requerir("INGESTA_JITTER_MAX"))
    time.sleep(random.uniform(minimo, maximo))


def backfill(cn, dias: int) -> None:
    with httpx.Client(follow_redirects=True) as cliente:
        for mercado in mercados_configurados():
            consultadas = fechas_consultadas(cn, mercado)
            pendientes = [f for f in rango_backfill(dias) if f not in consultadas]
            print(f"mercado {mercado}: {len(pendientes)} fechas pendientes de backfill")
            for fecha in pendientes:
                fecha_texto = fecha.strftime("%d/%m/%Y")
                resultado = consultar(cliente, mercado, fecha_texto)
                respuesta = resultado["respuesta"]
                consulta_id = registrar_bronze(
                    cn, mercado, fecha_texto, respuesta, 1, resultado["error"]
                )
                if respuesta is None or respuesta.status_code != 200:
                    print(f"  {fecha_texto}: fallo ({resultado['error']})")
                    cn.commit()
                    continue
                registros = parsear_tabla(respuesta.text)
                n = registrar_precios(cn, consulta_id, mercado, fecha, registros)
                print(f"  {fecha_texto}: {n} registros")
                cn.commit()
                pausa()


def mercados_configurados() -> list:
    return [m.strip() for m in requerir("SISAP_MERCADOS").split(",")]


def main() -> None:
    cn = conectar()
    if len(sys.argv) > 1 and sys.argv[1] == "backfill":
        dias = int(sys.argv[2]) if len(sys.argv) > 2 else 183
        print(f"backfill: ultimos {dias} dias (solo fechas sin data previa)")
        backfill(cn, dias)
        cn.close()
        return
    fecha_texto = sys.argv[1] if len(sys.argv) > 1 else (
        datetime.now(LIMA).date() - timedelta(days=1)
    ).strftime("%d/%m/%Y")
    dia, mes, anio = fecha_texto.split("/")
    fecha = date(int(anio), int(mes), int(dia))
    with httpx.Client(follow_redirects=True) as cliente:
        for mercado in mercados_configurados():
            consultadas = fechas_consultadas(cn, mercado)
            if fecha in consultadas:
                print(f"mercado {mercado} fecha {fecha_texto}: ya ingerida, se omite")
                continue
            resultado = consultar(cliente, mercado, fecha_texto)
            respuesta = resultado["respuesta"]
            consulta_id = registrar_bronze(
                cn, mercado, fecha_texto, respuesta, 1, resultado["error"]
            )
            if respuesta is None or respuesta.status_code != 200:
                print(f"mercado {mercado}: fallo ({resultado['error']})")
                cn.commit()
                continue
            registros = parsear_tabla(respuesta.text)
            n = registrar_precios(cn, consulta_id, mercado, fecha, registros)
            print(f"mercado {mercado} fecha {fecha_texto}: {n} registros mayoristas")
            cn.commit()
            pausa()
    cn.close()


if __name__ == "__main__":
    main()
