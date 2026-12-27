import hashlib
import io
import json
import os
import re
import time
from datetime import datetime, timezone

import boto3
import polars as pl

from src.entidades import resolver_entidad
from src.presentaciones import clasificar
from src.sisap_core import parsear_tabla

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
            titulo = producto.get("productName", "")
            canonico = resolver_entidad(titulo)
            presentacion = clasificar(titulo, item.get("name") or "")
            precio = float(oferta["Price"])
            precio_kg, precio_l = precio_por_medida(presentacion, precio)
            registros.append({
                "canonical_food_id": canonico,
                "producto_encontrado": titulo,
                "fuente": "VTEX",
                "tienda": tienda,
                "fecha_ingesta": ahora,
                "precio_actual": precio,
                "precio_normal": oferta.get("ListPrice"),
                "precio_por_kg": precio_kg,
                "precio_por_l": precio_l,
                "tipo_presentacion": presentacion["tipo"],
                "moneda": "PEN",
                "presentacion": item.get("name"),
                "sku": item.get("referenceCode"),
                "ean": item.get("ean"),
                "disponible": oferta.get("Availablity") == "available",
            })
    return registros


def precio_por_medida(presentacion: dict, precio: float) -> tuple:
    peso = presentacion.get("peso")
    unidad = presentacion.get("unidad_peso")
    if peso is None or peso <= 0:
        return None, None
    if unidad == "kg":
        return round(precio / peso, 4), None
    if unidad == "L":
        return None, round(precio / peso, 4)
    return None, None


def marcar_atipicos(df: pl.DataFrame, columna: str, factor_iqr: float,
                    min_muestras: int) -> pl.DataFrame:
    if df.height < min_muestras:
        return df.with_columns(pl.lit(False).alias("atipico"))
    estadisticas = df.group_by("producto_encontrado").agg(
        pl.col(columna).quantile(0.25).alias("q1"),
        pl.col(columna).quantile(0.75).alias("q3"),
        pl.col(columna).count().alias("muestras"),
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
                (pl.col(columna) < pl.col("piso"))
                | (pl.col(columna) > pl.col("techo"))
            )
        ).alias("atipico")
    ).drop("piso", "techo", "muestras")


def validar(registros: list, factor_iqr: float = FACTOR_IQR,
            min_muestras: int = MIN_MUESTRAS_ATIPICO) -> tuple:
    return validar_con_columna(registros, "precio_actual",
                               "producto_encontrado", factor_iqr,
                               min_muestras)


def validar_mayorista(registros: list, factor_iqr: float = FACTOR_IQR,
                      min_muestras: int = MIN_MUESTRAS_ATIPICO) -> tuple:
    if not registros:
        return pl.DataFrame(), pl.DataFrame()
    df = pl.DataFrame(registros)
    validos = df.filter(
        pl.col("precio_min").is_not_null()
        & (pl.col("precio_min") > 0)
        & pl.col("producto_sisap").str.strip_chars().str.len_chars().gt(0)
    )
    cuarentena = df.filter(
        pl.col("precio_min").is_null()
        | (pl.col("precio_min") <= 0)
        | pl.col("producto_sisap").str.strip_chars().str.len_chars().eq(0)
    )
    marcado = marcar_atipicos(
        validos.rename({"precio_min": "precio_actual",
                        "producto_sisap": "producto_encontrado"}),
        "precio_actual", factor_iqr, min_muestras)
    atipicos = marcado.filter(pl.col("atipico")).drop("atipico").rename(
        {"producto_encontrado": "producto_sisap",
         "precio_actual": "precio_min"})
    validos = marcado.filter(~pl.col("atipico")).drop("atipico").rename(
        {"producto_encontrado": "producto_sisap",
         "precio_actual": "precio_min"})
    if atipicos.height:
        cuarentena = pl.concat([cuarentena, atipicos])
    return validos, cuarentena


def validar_con_columna(registros: list, columna: str, producto: str,
                        factor_iqr: float,
                        min_muestras: int) -> tuple:
    if not registros:
        return pl.DataFrame(), pl.DataFrame()
    df = pl.DataFrame(registros)
    comparable = pl.any_horizontal(
        pl.col("precio_por_kg").is_not_null(),
        pl.col("precio_por_l").is_not_null(),
    )
    validos = df.filter(
        pl.col(columna).is_not_null()
        & (pl.col(columna) > 0)
        & pl.col(producto).str.strip_chars().str.len_chars().gt(0)
        & comparable
    )
    cuarentena = df.filter(
        pl.col(columna).is_null()
        | (pl.col(columna) <= 0)
        | pl.col(producto).str.strip_chars().str.len_chars().eq(0)
        | ~comparable
    )
    renombrado = validos.rename({producto: "producto_encontrado",
                                 columna: "precio_actual"})
    marcado = marcar_atipicos(renombrado, "precio_actual", factor_iqr,
                              min_muestras)
    atipicos = marcado.filter(pl.col("atipico")).drop(
        "atipico").rename({"producto_encontrado": producto,
                           "precio_actual": columna})
    validos = marcado.filter(~pl.col("atipico")).drop(
        "atipico").rename({"producto_encontrado": producto,
                           "precio_actual": columna})
    if atipicos.height:
        cuarentena = pl.concat([cuarentena, atipicos])
    return validos, cuarentena


def fecha_dato_de_llave(clave: str):
    coincidencia = re.search(r"mayorista-(\d{2})-(\d{2})-(\d{4})-", clave)
    if not coincidencia:
        return None
    dia, mes, anio = coincidencia.groups()
    return f"{anio}-{mes}-{dia}"


def normalizar_sisap(cuerpo: bytes, mercado: str, fecha_dato: str) -> list:
    registros = []
    ahora = datetime.now(timezone.utc).isoformat()
    for fila in parsear_tabla(cuerpo.decode("utf-8", errors="replace")):
        if fila.get("min") is None and fila.get("prom") is None:
            continue
        registros.append({
            "producto_sisap": fila.get("producto_sisap"),
            "variedad": fila.get("variedad"),
            "mercado": mercado,
            "fecha_dato": fecha_dato,
            "precio_min": fila.get("min"),
            "precio_prom": fila.get("prom"),
            "precio_max": fila.get("max"),
            "ingesta": ahora,
        })
    return registros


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
        fecha = datetime.now(timezone.utc).strftime("%Y/%m/%d/%H")
        particion = (f"year={datetime.now(timezone.utc).year}/"
                     f"month={datetime.now(timezone.utc).month:02d}/"
                     f"day={datetime.now(timezone.utc).day:02d}/"
                     f"hour={datetime.now(timezone.utc).hour:02d}")
        if fuente.startswith("vtex"):
            tienda = fuente.replace("vtex-", "")
            registros = normalizar_vtex(
                json.loads(cuerpo), cuerpo, tienda)
            carpeta = "staging"
        elif fuente.startswith("sisap"):
            mercado = fuente.replace("sisap-", "")
            fecha_dato = fecha_dato_de_llave(clave)
            if fecha_dato is None:
                continue
            registros = normalizar_sisap(cuerpo, mercado, fecha_dato)
            carpeta = "staging_mayorista"
            validos, cuarentena = validar_mayorista(
                registros, factor_iqr, min_muestras)
        else:
            continue
        if fuente.startswith("vtex"):
            validos, cuarentena = validar(registros, factor_iqr, min_muestras)
        if len(validos) and carpeta == "staging":
            resueltos = validos.filter(
                pl.col("canonical_food_id").is_not_null())
            cuarentena = pl.concat([
                cuarentena,
                validos.filter(pl.col("canonical_food_id").is_null()),
            ])
            validos = resueltos
        registrar_freshness(s3, config, fuente)
        if carpeta == "staging" and fuente.startswith("vtex"):
            registrar_presentacion(config, validos.to_dicts())
        if len(validos):
            cuerpo_validos = parquet_en_memoria(validos)
            s3.put_object(
                Bucket=staging,
                Key=(f"{carpeta}/{fuente}/{particion}/"
                     f"{hashlib.sha256(cuerpo_validos).hexdigest()}.parquet"),
                Body=cuerpo_validos,
            )
            procesados["validos"] += len(validos)
        if len(cuarentena):
            cuerpo_cuarentena = parquet_en_memoria(cuarentena)
            s3.put_object(
                Bucket=staging,
                Key=(f"quarantine/{fuente}/{fecha}/"
                     f"{hashlib.sha256(cuerpo_cuarentena).hexdigest()}.parquet"),
                Body=cuerpo_cuarentena,
            )
            procesados["cuarentena"] += len(cuarentena)
            publicar_alerta(
                config, "cuarentena",
                f"{fuente}: {len(cuarentena)} registros en cuarentena")
    return procesados


def parquet_en_memoria(df: pl.DataFrame) -> bytes:
    destino = io.BytesIO()
    df.write_parquet(destino)
    return destino.getvalue()


def registrar_freshness(s3, config: dict, fuente: str) -> None:
    tabla_nombre = config.get("DYNAMODB_TABLE")
    if not tabla_nombre:
        return
    fecha = datetime.now(timezone.utc).date().isoformat()
    dynamodb = boto3.resource("dynamodb")
    dynamodb.Table(tabla_nombre).put_item(Item={
        "pk": f"META#freshness#{fuente}",
        "fecha": fecha,
        "expira_en": int(time.time()) + 48 * 3600,
    })


def publicar_alerta(config: dict, motivo: str, detalle: str) -> None:
    tema = config.get("ALERTS_TOPIC_ARN")
    if not tema:
        return
    boto3.client("sns").publish(
        TopicArn=tema,
        Subject=f"[silver] {motivo}",
        Message=detalle,
    )


def registrar_presentacion(config: dict, registros: list) -> None:
    tabla_nombre = config.get("DYNAMODB_TABLE")
    if not tabla_nombre:
        return
    tabla = boto3.resource("dynamodb").Table(tabla_nombre)
    for registro in registros:
        sku = registro.get("sku")
        canonico = registro.get("canonical_food_id")
        presentacion = registro.get("presentacion")
        if not sku or not canonico:
            continue
        pk = f"META#presentacion#{sku}"
        anterior = tabla.get_item(Key={"pk": pk}).get("Item")
        if anterior and anterior.get("presentacion") != presentacion:
            publicar_alerta(
                config, "cambio de presentacion",
                f"{canonico} ({sku}): "
                f"{anterior.get('presentacion')} -> {presentacion}")
        tabla.put_item(Item={
            "pk": pk,
            "fecha": datetime.now(timezone.utc).date().isoformat(),
            "presentacion": presentacion,
            "expira_en": int(time.time()) + 30 * 24 * 3600,
        })
