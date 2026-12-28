import hashlib
import json
import os
import random
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import boto3
import httpx

from src.sisap_core import construir_cuerpo, esquema_inesperado, parsear_tabla

LIMA = ZoneInfo("America/Lima")


def cargar_configuracion() -> dict:
    configuracion = dict(os.environ)
    raiz = os.environ.get("PARAM_ROOT")
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") and raiz:
        cliente = boto3.client("ssm")
        paginador = cliente.get_paginator("get_parameters_by_path")
        for pagina in paginador.paginate(Path=raiz, Recursive=True):
            for parametro in pagina["Parameters"]:
                configuracion[parametro["Name"].split("/")[-1]] = parametro["Value"]
    return configuracion


def poner_en_bronze(s3, bucket, mercado, fecha_texto, respuesta) -> str:
    ahora = datetime.now(timezone.utc)
    contenido = respuesta.content
    clave = (
        f"bronze/sisap-{mercado}/year={ahora.year}/month={ahora.month:02d}/"
        f"day={ahora.day:02d}/hour={ahora.hour:02d}/"
        f"mayorista-{fecha_texto.replace('/', '-')}-{ahora.strftime('%H%M%S')}.html"
    )
    s3.put_object(
        Bucket=bucket,
        Key=clave,
        Body=contenido,
        ContentType="text/html",
        Metadata={
            "source": "sisap",
            "market": mercado,
            "query-date": fecha_texto,
            "status": str(respuesta.status_code),
            "hash": hashlib.sha256(contenido).hexdigest(),
            "ingested-at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    )
    return clave


def fecha_objetivo(ahora_lima=None) -> str:
    ahora = ahora_lima or datetime.now(LIMA)
    fecha = ahora.date()
    if ahora.hour < 12:
        fecha = fecha - timedelta(days=1)
    return fecha.strftime("%d/%m/%Y")


def procesar(config: dict) -> dict:
    bucket = config["BRONZE_BUCKET"]
    mercados = [m.strip() for m in config["SISAP_MERCADOS"].split(",")]
    portal = config["SISAP_URL"]
    reintentos = int(config["INGESTA_REINTENTOS"])
    tiempo = float(config["INGESTA_TIMEOUT"])
    fecha_texto = fecha_objetivo()
    s3 = boto3.client("s3")
    resumen = {"fecha": fecha_texto, "escritos": 0, "fallos": 0,
               "descartados": 0, "detalles_descartes": []}
    with httpx.Client(follow_redirects=True) as cliente:
        for mercado in mercados:
            respuesta = None
            error = None
            for intento in range(1, reintentos + 1):
                try:
                    respuesta = cliente.post(
                        portal,
                        content=construir_cuerpo(mercado, fecha_texto),
                        headers={
                            "Content-Type": "application/x-www-form-urlencoded",
                            "User-Agent": config["INGESTA_USER_AGENT"],
                            "Referer": "http://sistemas.midagri.gob.pe/sisap/portal2/mayorista/",
                        },
                        timeout=tiempo,
                    )
                    if respuesta.status_code == 200:
                        error = None
                        break
                    error = f"codigo_http={respuesta.status_code}"
                except httpx.HTTPError as excepcion:
                    error = str(excepcion)
                time.sleep(2 ** intento)
            if respuesta is None:
                resumen["fallos"] += 1
                print(json.dumps({"evento": "fallo_sisap", "mercado": mercado,
                                  "error": error}))
                continue
            clave = poner_en_bronze(s3, bucket, mercado, fecha_texto, respuesta)
            resumen["escritos"] += 1
            print(json.dumps({"evento": "bronze_escrito", "clave": clave}))
            if respuesta.status_code != 200:
                resumen["fallos"] += 1
                print(json.dumps({"evento": "fallo_sisap", "mercado": mercado,
                                  "error": error}))
                continue
            if esquema_inesperado(respuesta.text):
                resumen["descartados"] += 1
                resumen["detalles_descartes"].append(
                    {"motivo": "esquema_inesperado", "mercado": mercado,
                     "fecha": fecha_texto})
                continue
            registros = parsear_tabla(respuesta.text)
            if not registros:
                resumen["descartados"] += 1
                resumen["detalles_descartes"].append(
                    {"motivo": "sin_resultados", "mercado": mercado,
                     "fecha": fecha_texto})
                continue
            time.sleep(random.uniform(float(config["INGESTA_JITTER_MIN"]),
                                      float(config["INGESTA_JITTER_MAX"])))
    if resumen["fallos"] or resumen["descartados"]:
        publicar_alerta("sisap", resumen, config)
    return resumen


def publicar_alerta(fuente: str, resumen: dict, config: dict) -> None:
    tema_arn = config.get("ALERTS_TOPIC_ARN")
    if not tema_arn:
        return
    boto3.client("sns").publish(
        TopicArn=tema_arn,
        Subject=f"[{fuente}] alerta de ingesta",
        Message=json.dumps(resumen, ensure_ascii=False),
    )


def handler(evento, contexto) -> dict:
    config = cargar_configuracion()
    return procesar(config)
