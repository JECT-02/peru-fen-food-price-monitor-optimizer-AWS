import hashlib
import json
import os
import random
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import boto3
import httpx

from src.catalogo import TERMINOS
from src.vtex_core import construir_url, descargar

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


def poner_en_bronze(s3, bucket, cadena, termino, respuesta) -> str:
    ahora = datetime.now(timezone.utc)
    fuente = "vtex"
    contenido = respuesta.content
    clave = (
        f"bronze/vtex-{cadena}/year={ahora.year}/month={ahora.month:02d}/"
        f"day={ahora.day:02d}/hour={ahora.hour:02d}/"
        f"{termino.replace(' ', '-')}-{ahora.strftime('%H%M%S')}-{random.randint(100, 999)}.json"
    )
    s3.put_object(
        Bucket=bucket,
        Key=clave,
        Body=contenido,
        ContentType="application/json",
        Metadata={
            "source": fuente,
            "store": cadena,
            "term": termino,
            "status": str(respuesta.status_code),
            "hash": hashlib.sha256(contenido).hexdigest(),
            "ingested-at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    )
    return clave


def publicar_alerta(fuente: str, resumen: dict, config: dict) -> None:
    tema_arn = config.get("ALERTS_TOPIC_ARN")
    if not tema_arn:
        return
    boto3.client("sns").publish(
        TopicArn=tema_arn,
        Subject=f"[{fuente}] alerta de ingesta",
        Message=json.dumps(resumen, ensure_ascii=False),
    )


def sin_resultados(respuesta) -> bool:
    try:
        datos = respuesta.json()
    except ValueError:
        return False
    return isinstance(datos, list) and len(datos) == 0


def esquema_inesperado(respuesta) -> bool:
    try:
        datos = respuesta.json()
    except ValueError:
        return True
    if not isinstance(datos, list) or not datos:
        return False
    producto = datos[0]
    items = producto.get("items") or []
    if not items:
        return True
    vendedor = (items[0].get("sellers") or [{}])[0]
    oferta = vendedor.get("commertialOffer") or {}
    return "productName" not in producto or "Price" not in oferta


def procesar(config: dict) -> dict:
    bucket = config["BRONZE_BUCKET"]
    tiendas = [t.strip() for t in config["INGESTA_TIENDAS"].split(",")]
    resultados = int(config["INGESTA_RESULTADOS"])
    reintentos = int(config["INGESTA_REINTENTOS"])
    tiempo = float(config["INGESTA_TIMEOUT"])
    cabeceras = {
        "Accept": "application/json",
        "User-Agent": config["INGESTA_USER_AGENT"],
    }
    s3 = boto3.client("s3")
    resumen = {"escritos": 0, "fallos": 0}
    with httpx.Client(follow_redirects=True) as cliente:
        for termino in TERMINOS.values():
            for tienda in tiendas:
                url = construir_url(config[f"INGESTA_URL_{tienda.upper()}"],
                                    termino, resultados)
                respuesta, error, _ = descargar(cliente, url, cabeceras,
                                                reintentos, tiempo)
                if respuesta is None or respuesta.status_code not in (200, 206):
                    resumen["fallos"] += 1
                    print(json.dumps({"evento": "fallo_vtex", "tienda": tienda,
                                      "termino": termino, "error": error or
                                      f"codigo_http={respuesta.status_code}"}))
                    continue
                if sin_resultados(respuesta):
                    publicar_alerta(
                        "vtex", {"sin_resultados": True, "tienda": tienda,
                                 "termino": termino}, config)
                    continue
                if esquema_inesperado(respuesta):
                    publicar_alerta(
                        "vtex", {"esquema_inesperado": True,
                                 "tienda": tienda, "termino": termino},
                        config)
                    continue
                clave = poner_en_bronze(s3, bucket, tienda, termino, respuesta)
                resumen["escritos"] += 1
                print(json.dumps({"evento": "bronze_escrito", "clave": clave}))
                time.sleep(random.uniform(float(config["INGESTA_JITTER_MIN"]),
                                          float(config["INGESTA_JITTER_MAX"])))
    if resumen["fallos"]:
        publicar_alerta("vtex", resumen, config)
    return resumen


def handler(evento, contexto) -> dict:
    config = cargar_configuracion()
    return procesar(config)
