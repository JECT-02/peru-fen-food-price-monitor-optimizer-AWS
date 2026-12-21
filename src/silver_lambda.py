import hashlib
import json
import os
from datetime import datetime, timezone

import boto3
import polars as pl

SALTOS_MAX_PCT = 3.0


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


def normalizar_vtex(entrada: dict, cuerpo: bytes, tienda: str) -> list:
    registros = []
    ahora = datetime.now(timezone.utc).isoformat()
    for producto in entrada:
        for item in producto.get("items", []):
            vendedor = (item.get("sellers") or [{}])[0]
            oferta = vendedor.get("commertialOffer") or {}
            if oferta.get("Price") is None:
                continue
            registros.append({
                "canonical_food_id": None,
                "producto_encontrado": producto.get("productName", ""),
                "fuente": "VTEX",
                "tienda": tienda,
                "fecha_ingesta": ahora,
                "precio_actual": float(oferta["Price"]),
                "precio_normal": oferta.get("ListPrice"),
                "moneda": "PEN",
                "presentacion": item.get("name"),
                "sku": item.get("referenceCode"),
                "ean": item.get("ean"),
                "disponible": oferta.get("Availablity") == "available",
            })
    return registros


def validar(registros: list) -> tuple:
    if not registros:
        return pl.DataFrame(), pl.DataFrame()
    df = pl.DataFrame(registros)
    validos = df.filter(
        pl.col("precio_actual").is_not_null()
        & (pl.col("precio_actual") > 0)
        & pl.col("producto_encontrado").str.strip().str.len().gt(0)
    )
    cuarentena = df.filter(
        pl.col("precio_actual").is_null()
        | (pl.col("precio_actual") <= 0)
        | pl.col("producto_encontrado").str.strip().str.len().eq(0)
    )
    return validos, cuarentena


def handler(evento, contexto) -> dict:
    config = cargar_configuracion()
    s3 = boto3.client("s3")
    bucket = config["BRONZE_BUCKET"]
    staging = config["STAGING_BUCKET"]
    procesados = {"validos": 0, "cuarentena": 0}
    for registro in evento.get("Records", []):
        clave = registro["s3"]["object"]["key"]
        cuerpo = s3.get_object(Bucket=bucket, Key=clave)["Body"].read()
        fuente = clave.split("/")[1]
        if fuente.startswith("vtex"):
            tienda = fuente.replace("vtex-", "")
            registros = normalizar_vtex(
                json.loads(cuerpo), cuerpo, tienda)
        else:
            continue
        validos, cuarentena = validar(registros)
        fecha = datetime.now(timezone.utc).strftime("%Y/%m/%d/%H")
        if len(validos):
            cuerpo_validos = validos.write_parquet()
            s3.put_object(
                Bucket=staging,
                Key=f"staging/{fuente}/{fecha}/{hashlib.sha256(cuerpo_validos).hexdigest()}.parquet",
                Body=cuerpo_validos,
            )
            procesados["validos"] += len(validos)
        if len(cuarentena):
            cuerpo_cuarentena = cuarentena.write_parquet()
            s3.put_object(
                Bucket=staging,
                Key=f"quarantine/{fuente}/{fecha}/{hashlib.sha256(cuerpo_cuarentena).hexdigest()}.parquet",
                Body=cuerpo_cuarentena,
            )
            procesados["cuarentena"] += len(cuarentena)
    return procesados
