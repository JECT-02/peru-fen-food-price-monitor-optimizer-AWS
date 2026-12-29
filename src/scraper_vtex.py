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
    if not isinstance(datos, list):
        return True
    if not datos:
        return False
    producto = datos[0]
    items = producto.get("items") or []
    if not items:
        return True
    vendedor = (items[0].get("sellers") or [{}])[0]
    oferta = vendedor.get("commertialOffer") or {}
    return "productName" not in producto or "Price" not in oferta


LOTE_CONSULTAS_DEFAULT = 50
MARGEN_TIEMPO_MS = 15000


def hay_tiempo(contexto) -> bool:
    if contexto is None or not hasattr(contexto,
                                       "get_remaining_time_in_millis"):
        return True
    return contexto.get_remaining_time_in_millis() > MARGEN_TIEMPO_MS


def procesar(config: dict, contexto=None, tienda: str | None = None) -> dict:
    bucket = config["BRONZE_BUCKET"]
    tiendas_config = [t.strip() for t in config["INGESTA_TIENDAS"].split(",")]
    tiendas = [tienda] if tienda else tiendas_config
    resultados = int(config["INGESTA_RESULTADOS"])
    reintentos = int(config["INGESTA_REINTENTOS"])
    tiempo = float(config["INGESTA_TIMEOUT"])
    lote = max(1, int(config.get("INGESTA_LOTE", LOTE_CONSULTAS_DEFAULT)))
    cabeceras = {
        "Accept": "application/json",
        "User-Agent": config["INGESTA_USER_AGENT"],
    }
    consultas = [(termino, tienda)
                 for termino in TERMINOS.values()
                 for tienda in tiendas]
    s3 = boto3.client("s3")
    resumen = {"escritos": 0, "fallos": 0, "descartados": 0,
               "interrumpidos": 0, "detalles_descartes": []}
    respuestas_con_productos = 0
    with httpx.Client(follow_redirects=True) as cliente:
        for inicio in range(0, len(consultas), lote):
            for indice, (termino, tienda) in enumerate(
                    consultas[inicio:inicio + lote], start=inicio):
                if not hay_tiempo(contexto):
                    resumen["interrumpidos"] = len(consultas) - indice
                    print(json.dumps({"evento": "vtex_interrumpido",
                                      "pendientes": resumen["interrumpidos"]}))
                    break
                url = construir_url(config[f"INGESTA_URL_{tienda.upper()}"],
                                    termino, resultados)
                try:
                    respuesta, error, _ = descargar(
                        cliente, url, cabeceras, reintentos, tiempo)
                    if respuesta is None:
                        resumen["fallos"] += 1
                        print(json.dumps({
                            "evento": "fallo_vtex", "tienda": tienda,
                            "termino": termino, "error": error}))
                        continue
                    clave = poner_en_bronze(
                        s3, bucket, tienda, termino, respuesta)
                    resumen["escritos"] += 1
                    print(json.dumps({"evento": "bronze_escrito",
                                      "clave": clave}))
                    if respuesta.status_code not in (200, 206):
                        resumen["fallos"] += 1
                        print(json.dumps({
                            "evento": "fallo_vtex", "tienda": tienda,
                            "termino": termino,
                            "error": f"codigo_http={respuesta.status_code}"}))
                        continue
                    if sin_resultados(respuesta):
                        resumen["descartados"] += 1
                        resumen["detalles_descartes"].append(
                            {"motivo": "sin_resultados", "tienda": tienda,
                             "termino": termino})
                        continue
                    respuestas_con_productos += 1
                    if esquema_inesperado(respuesta):
                        resumen["descartados"] += 1
                        resumen["detalles_descartes"].append(
                            {"motivo": "esquema_inesperado", "tienda": tienda,
                             "termino": termino})
                finally:
                    time.sleep(random.uniform(
                        float(config["INGESTA_JITTER_MIN"]),
                        float(config["INGESTA_JITTER_MAX"])))
            if resumen["interrumpidos"]:
                break
    hay_esquema = any(
        detalle.get("motivo") == "esquema_inesperado"
        for detalle in resumen["detalles_descartes"])
    if (resumen["fallos"] or resumen["interrumpidos"] or hay_esquema
            or respuestas_con_productos == 0):
        publicar_alerta("vtex", resumen, config)
    return resumen


def handler(evento, contexto) -> dict:
    config = cargar_configuracion()
    tienda = evento.get("tienda") if isinstance(evento, dict) else None
    return procesar(config, contexto, tienda)
