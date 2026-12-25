import hashlib
import io
import json
import os
from datetime import datetime, timezone

import boto3
import polars as pl

FACTOR_IQR = 1.5
MIN_MUESTRAS_ATIPICO = 5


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


def marcar_atipicos(df: pl.DataFrame, factor_iqr: float,
                    min_muestras: int) -> pl.DataFrame:
    if df.height < min_muestras:
        return df.with_columns(pl.lit(False).alias("atipico"))
    estadisticas = df.group_by("producto_encontrado").agg(
        pl.col("precio_actual").quantile(0.25).alias("q1"),
        pl.col("precio_actual").quantile(0.75).alias("q3"),
        pl.col("precio_actual").count().alias("muestras"),
    ).with_columns(
        (pl.col("q1") - factor_iqr * (pl.col("q3") - pl.col("q1")))
        .alias("piso"),
        (pl.col("q3") + factor_iqr * (pl.col("q3") - pl.col("q1")))
        .alias("techo"),
    )
    return df.join(
        estadisticas.select("producto_encontrado", "piso", "techo",
                            "muestras"),
        on="producto_encontrado",
        how="left",
    ).with_columns(
        (
            (pl.col("muestras") >= min_muestras)
            & (
                (pl.col("precio_actual") < pl.col("piso"))
                | (pl.col("precio_actual") > pl.col("techo"))
            )
        ).alias("atipico")
    ).drop("piso", "techo", "muestras")


def validar(registros: list, factor_iqr: float = FACTOR_IQR,
            min_muestras: int = MIN_MUESTRAS_ATIPICO) -> tuple:
    if not registros:
        return pl.DataFrame(), pl.DataFrame()
    df = pl.DataFrame(registros)
    validos = df.filter(
        pl.col("precio_actual").is_not_null()
        & (pl.col("precio_actual") > 0)
        & pl.col("producto_encontrado").str.strip_chars().str.len_chars().gt(0)
    )
    cuarentena = df.filter(
        pl.col("precio_actual").is_null()
        | (pl.col("precio_actual") <= 0)
        | pl.col("producto_encontrado").str.strip_chars().str.len_chars().eq(0)
    )
    validos = marcar_atipicos(validos, factor_iqr, min_muestras)
    atipicos = validos.filter(pl.col("atipico")).drop("atipico")
    validos = validos.filter(~pl.col("atipico")).drop("atipico")
    if atipicos.height:
        cuarentena = pl.concat([cuarentena, atipicos])
    return validos, cuarentena


def llaves_del_dia(s3, bucket: str) -> list:
    hoy = datetime.now(timezone.utc).date()
    prefijo = f"year={hoy.year}/month={hoy.month:02d}/day={hoy.day:02d}/"
    paginador = s3.get_paginator("list_objects_v2")
    llaves = []
    for pagina in paginador.paginate(Bucket=bucket, Prefix="bronze/"):
        for objeto in pagina.get("Contents", []):
            if prefijo in objeto["Key"]:
                llaves.append(objeto["Key"])
    return llaves


def handler(evento, contexto) -> dict:
    config = cargar_configuracion()
    factor_iqr = float(config.get("FACTOR_IQR", FACTOR_IQR))
    min_muestras = int(config.get("MIN_MUESTRAS_ATIPICO", MIN_MUESTRAS_ATIPICO))
    s3 = boto3.client("s3")
    bucket = config["BRONZE_BUCKET"]
    staging = config["STAGING_BUCKET"]
    procesados = {"validos": 0, "cuarentena": 0}
    llaves = evento.get("llaves") or llaves_del_dia(s3, bucket)
    for clave in llaves:
        cuerpo = s3.get_object(Bucket=bucket, Key=clave)["Body"].read()
        fuente = clave.split("/")[1]
        if fuente.startswith("vtex"):
            tienda = fuente.replace("vtex-", "")
            registros = normalizar_vtex(
                json.loads(cuerpo), cuerpo, tienda)
        else:
            continue
        validos, cuarentena = validar(registros, factor_iqr, min_muestras)
        fecha = datetime.now(timezone.utc).strftime("%Y/%m/%d/%H")
        if len(validos):
            cuerpo_validos = parquet_en_memoria(validos)
            s3.put_object(
                Bucket=staging,
                Key=f"staging/{fuente}/{fecha}/{hashlib.sha256(cuerpo_validos).hexdigest()}.parquet",
                Body=cuerpo_validos,
            )
            procesados["validos"] += len(validos)
        if len(cuarentena):
            cuerpo_cuarentena = parquet_en_memoria(cuarentena)
            s3.put_object(
                Bucket=staging,
                Key=f"quarantine/{fuente}/{fecha}/{hashlib.sha256(cuerpo_cuarentena).hexdigest()}.parquet",
                Body=cuerpo_cuarentena,
            )
            procesados["cuarentena"] += len(cuarentena)
    return procesados


def parquet_en_memoria(df: pl.DataFrame) -> bytes:
    destino = io.BytesIO()
    df.write_parquet(destino)
    return destino.getvalue()
