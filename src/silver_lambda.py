import hashlib
import io
import json
import math
import os
import re
import time
from datetime import date, datetime, timedelta, timezone

import boto3
import polars as pl

from src.catalogo import (
    CATEGORIAS_EXCLUIDAS,
    CATEGORIAS_REQUERIDAS,
    CLASE_CATEGORIAS,
    PRODUCTO_CLASE,
    UNIDAD_ESPERADA,
)
from src.entidades import normalizar, resolver_entidad
from src.presentaciones import clasificar
from src.sisap_core import esquema_inesperado, parsear_tabla

FACTOR_IQR = 1.5
MIN_MUESTRAS_ATIPICO = 5
VENTANA_DIAS_ATIPICO = 7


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


CATEGORIAS_RECHAZADAS = (
    "conserva", "enlatad", "golosina", "snack", "bebida", "jugo",
    "nectar", "mermelada",
)


def en_clase(producto: dict, canonico: str) -> bool:
    clases = PRODUCTO_CLASE.get(canonico)
    if not clases:
        return True
    categorias_raw = producto.get("categories") or []
    if not categorias_raw:
        return True
    categorias = normalizar(" ".join(categorias_raw))
    if any(palabra in categorias for palabra in CATEGORIAS_RECHAZADAS):
        return False
    requeridas = CATEGORIAS_REQUERIDAS.get(canonico, ())
    if requeridas and not all(palabra in categorias for palabra in requeridas):
        return False
    excluidas = CATEGORIAS_EXCLUIDAS.get(canonico, ())
    if any(palabra in categorias for palabra in excluidas):
        return False
    genericas = {"frescos"}
    por_clase = {
        clase: any(
            palabra in categorias
            for palabra in palabras
            if palabra not in genericas
        )
        for clase, palabras in CLASE_CATEGORIAS.items()
    }
    if not any(por_clase.values()):
        return False
    return any(por_clase.get(clase, False) for clase in clases)


def _sku_de_item(item: dict):
    referencia = item.get("referenceCode")
    if referencia:
        return str(referencia)
    identificador = item.get("itemId")
    return str(identificador) if identificador is not None else None


def _registro_vtex_invalido(titulo: str, tienda: str,
                            ahora: str, item: dict | None = None) -> dict:
    item = item if isinstance(item, dict) else {}
    return {
        "canonical_food_id": None,
        "producto_encontrado": str(titulo or "registro VTEX invalido"),
        "fuente": "VTEX",
        "tienda": tienda,
        "fecha_ingesta": ahora,
        "precio_actual": None,
        "precio_normal": None,
        "precio_por_kg": None,
        "precio_por_l": None,
        "tipo_presentacion": None,
        "moneda": "PEN",
        "presentacion": item.get("name"),
        "sku": _sku_de_item(item),
        "ean": item.get("ean"),
        "disponible": False,
    }


def _precio_normal_valido(valor) -> float | None:
    if valor is None or valor == "":
        return None
    numero = float(valor)
    if not math.isfinite(numero) or numero < 0:
        raise ValueError("precio_normal invalido")
    return numero


def normalizar_vtex(entrada: dict, tienda: str,
                    fecha_ingesta: str | None = None) -> list:
    registros = []
    ahora = fecha_ingesta or datetime.now(timezone.utc).isoformat()
    if not isinstance(entrada, list):
        return [_registro_vtex_invalido("", tienda, ahora)]
    for producto in entrada:
        if not isinstance(producto, dict):
            registros.append(_registro_vtex_invalido("", tienda, ahora))
            continue
        titulo = producto.get("productName", "")
        try:
            canonico = resolver_entidad(titulo)
            if canonico and not en_clase(producto, canonico):
                continue
            items = producto.get("items", [])
            if not isinstance(items, list):
                raise TypeError("items no es una lista")
        except (TypeError, ValueError, AttributeError, KeyError):
            registros.append(_registro_vtex_invalido(titulo, tienda, ahora))
            continue
        for item in items:
            try:
                if not isinstance(item, dict):
                    raise TypeError("item no es un objeto")
                vendedor = (item.get("sellers") or [{}])[0]
                if not isinstance(vendedor, dict):
                    raise TypeError("vendedor invalido")
                oferta = vendedor.get("commertialOffer") or {}
                if not isinstance(oferta, dict):
                    raise TypeError("oferta invalida")
                presentacion = clasificar(
                    titulo, item.get("name") or "",
                    item.get("measurementUnit"))
                if oferta.get("Price") is None:
                    registros.append(_registro_vtex_invalido(
                        titulo, tienda, ahora, item))
                    continue
                precio = float(oferta["Price"])
                if not math.isfinite(precio):
                    raise ValueError("precio invalido")
                precio_normal = _precio_normal_valido(oferta.get("ListPrice"))
                precio_kg, precio_l = precio_por_medida(presentacion, precio)
                unidad_esperada = UNIDAD_ESPERADA.get(canonico)
                if unidad_esperada == "kg" and precio_kg is None:
                    continue
                if unidad_esperada == "L" and precio_l is None:
                    continue
            except (TypeError, ValueError, IndexError, AttributeError,
                    KeyError, OverflowError):
                registros.append(
                    _registro_vtex_invalido(titulo, tienda, ahora,
                                            item if isinstance(item, dict)
                                            else None))
                continue
            registros.append({
                "canonical_food_id": canonico,
                "producto_encontrado": titulo,
                "fuente": "VTEX",
                "tienda": tienda,
                "fecha_ingesta": ahora,
                "precio_actual": precio,
                "precio_normal": precio_normal,
                "precio_por_kg": precio_kg,
                "precio_por_l": precio_l,
                "tipo_presentacion": presentacion["tipo"],
                "moneda": "PEN",
                "presentacion": item.get("name"),
                "sku": _sku_de_item(item),
                "ean": item.get("ean"),
                "disponible": es_disponible(oferta),
            })
    return registros


def es_disponible(oferta: dict) -> bool:
    is_available = oferta.get("IsAvailable")
    if isinstance(is_available, bool):
        return is_available
    available = oferta.get("Available")
    if isinstance(available, bool):
        return available
    if isinstance(available, str):
        return available.lower() == "available"
    if oferta.get("Availablity") == "available":
        return True
    cantidad = oferta.get("AvailableQuantity")
    if isinstance(cantidad, (int, float)):
        return cantidad > 0
    return False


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
                    min_muestras: int,
                    grupo: str = "producto_encontrado",
                    contexto: pl.DataFrame | None = None) -> pl.DataFrame:
    base = df.select(grupo, columna)
    if contexto is not None and contexto.height:
        base = pl.concat([base, contexto.select(grupo, columna)])
    estadisticas = base.group_by(grupo).agg(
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
        estadisticas.select(grupo, "piso", "techo",
                            "muestras"),
        on=grupo,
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


def _historial_dataframe(historial: list, texto: list,
                         numericas: list) -> pl.DataFrame:
    filas = []
    for registro in historial:
        if not isinstance(registro, dict):
            continue
        fila = {}
        for columna in texto:
            valor = registro.get(columna)
            fila[columna] = str(valor) if valor is not None else None
        for columna in numericas:
            valor = registro.get(columna)
            try:
                fila[columna] = (float(valor)
                                 if valor not in (None, "") else None)
            except (TypeError, ValueError):
                fila[columna] = None
        filas.append(fila)
    esquema = {columna: pl.String for columna in texto}
    esquema.update({columna: pl.Float64 for columna in numericas})
    return pl.DataFrame(filas, schema=esquema, strict=False)


def _precio_normalizado(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(
        pl.coalesce(pl.col("precio_por_kg"), pl.col("precio_por_l"))
        .alias("precio_normalizado"),
        pl.when(pl.col("precio_por_kg").is_not_null())
        .then(pl.lit("kg"))
        .otherwise(pl.lit("L"))
        .alias("unidad_precio"),
    )


def validar(registros: list, factor_iqr: float = FACTOR_IQR,
            min_muestras: int = MIN_MUESTRAS_ATIPICO,
            historial: list | None = None) -> tuple:
    if not registros:
        return pl.DataFrame(), pl.DataFrame()
    df = pl.DataFrame(registros)
    comparable = pl.any_horizontal(
        pl.col("precio_por_kg").is_not_null(),
        pl.col("precio_por_l").is_not_null(),
    )
    validos = df.filter(
        pl.col("precio_actual").is_not_null()
        & (pl.col("precio_actual") > 0)
        & pl.col("producto_encontrado").str.strip_chars().str.len_chars().gt(0)
        & comparable
    )
    cuarentena = df.filter(
        pl.col("precio_actual").is_null()
        | (pl.col("precio_actual") <= 0)
        | pl.col("producto_encontrado").str.strip_chars().str.len_chars().eq(0)
        | ~comparable
    )
    if validos.height:
        grupo_base = ("canonical_food_id"
                      if "canonical_food_id" in validos.columns
                      else "producto_encontrado")
        normalizado = _precio_normalizado(validos).with_columns(
            (pl.col(grupo_base).cast(pl.String) + pl.lit("|")
             + pl.col("unidad_precio")).alias("grupo_precio")
        )
        contexto = None
        if historial:
            claves = set().union(*(
                r.keys() for r in historial if isinstance(r, dict)))
            if {"canonical_food_id", "precio_por_kg",
                    "precio_por_l"} <= claves:
                hist = _historial_dataframe(
                    historial, ["canonical_food_id"],
                    ["precio_por_kg", "precio_por_l"])
                hist_norm = _precio_normalizado(hist).filter(
                    pl.col("precio_normalizado").is_not_null()
                ).with_columns(
                    (pl.col("canonical_food_id").cast(pl.String)
                     + pl.lit("|") + pl.col("unidad_precio")).alias(
                         "grupo_precio")
                )
                contexto = hist_norm.select(
                    "grupo_precio", "precio_normalizado")
        marcado = marcar_atipicos(
            normalizado, "precio_normalizado", factor_iqr, min_muestras,
            "grupo_precio", contexto)
        auxiliares = ("precio_normalizado", "unidad_precio", "grupo_precio")
        atipicos = marcado.filter(pl.col("atipico")).drop(
            "atipico", *auxiliares)
        validos = marcado.filter(~pl.col("atipico")).drop(
            "atipico", *auxiliares)
        if atipicos.height:
            cuarentena = pl.concat([cuarentena, atipicos])
    return validos, cuarentena


def validar_con_columna(registros: list, columna: str, producto: str,
                        factor_iqr: float, min_muestras: int,
                        historial: list | None = None) -> tuple:
    return validar(registros, factor_iqr, min_muestras, historial)


def _grupo_mayorista(df: pl.DataFrame) -> pl.DataFrame:
    if "variedad" not in df.columns:
        df = df.with_columns(pl.lit("").alias("variedad"))
    return df.with_columns(
        (pl.col("producto_sisap").cast(pl.String).fill_null("")
         + pl.lit("|") + pl.col("variedad").cast(pl.String).fill_null(""))
        .alias("grupo_mayorista")
    )


def validar_mayorista(registros: list, factor_iqr: float = FACTOR_IQR,
                      min_muestras: int = MIN_MUESTRAS_ATIPICO,
                      historial: list | None = None) -> tuple:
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
    if validos.height:
        contexto = None
        if historial:
            claves = set().union(*(
                r.keys() for r in historial if isinstance(r, dict)))
            if {"precio_min", "producto_sisap"} <= claves:
                hist = _historial_dataframe(
                    historial, ["producto_sisap", "variedad"],
                    ["precio_min"])
                contexto = _grupo_mayorista(hist).select(
                    "grupo_mayorista", "precio_min")
        marcado = marcar_atipicos(
            _grupo_mayorista(validos), "precio_min", factor_iqr,
            min_muestras, "grupo_mayorista", contexto)
        atipicos = marcado.filter(pl.col("atipico")).drop(
            "atipico", "grupo_mayorista")
        validos = marcado.filter(~pl.col("atipico")).drop(
            "atipico", "grupo_mayorista")
        if atipicos.height:
            cuarentena = pl.concat([cuarentena, atipicos])
    return validos, cuarentena


def fecha_dato_de_llave(clave: str):
    coincidencia = re.search(r"mayorista-(\d{2})-(\d{2})-(\d{4})-", clave)
    if not coincidencia:
        return None
    dia, mes, anio = coincidencia.groups()
    return f"{anio}-{mes}-{dia}"


def normalizar_sisap(cuerpo: bytes, mercado: str, fecha_dato: str,
                     fecha_ingesta: str | None = None) -> list:
    registros = []
    ahora = fecha_ingesta or datetime.now(timezone.utc).isoformat()
    html = cuerpo.decode("utf-8", errors="replace")
    if esquema_inesperado(html):
        return registros
    for fila in parsear_tabla(html):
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


def fecha_de_particion(llave: str):
    coincidencia = re.search(
        r"year=(\d{4})/month=(\d{2})/day=(\d{2})/", llave)
    if not coincidencia:
        return None
    anio, mes, dia = (int(parte) for parte in coincidencia.groups())
    return date(anio, mes, dia)


def particion_de_llave(llave: str) -> str:
    coincidencia = re.search(
        r"year=(\d{4})/month=(\d{2})/day=(\d{2})/hour=(\d{2})/", llave)
    if coincidencia:
        anio, mes, dia, hora = coincidencia.groups()
        return (f"year={anio}/month={mes}/day={dia}/hour={hora}")
    ahora = datetime.now(timezone.utc)
    return (f"year={ahora.year}/month={ahora.month:02d}/"
            f"day={ahora.day:02d}/hour={ahora.hour:02d}")


def leer_historial(s3, staging: str, carpeta: str, fuente: str, hoy: date,
                   dias: int) -> list:
    limite = hoy - timedelta(days=dias)
    prefijo_carpeta = f"{carpeta}/"
    prefijo_archivo = f"{fuente}-"
    paginador = s3.get_paginator("list_objects_v2")
    registros = []
    for pagina in paginador.paginate(Bucket=staging, Prefix=prefijo_carpeta):
        for objeto in pagina.get("Contents", []):
            llave = objeto["Key"]
            nombre = llave.rsplit("/", 1)[-1]
            if (not llave.startswith(prefijo_carpeta)
                    or not nombre.startswith(prefijo_archivo)
                    or not llave.endswith(".parquet")):
                continue
            fecha = fecha_de_particion(llave)
            if fecha is None or fecha >= hoy or fecha < limite:
                continue
            cuerpo = s3.get_object(Bucket=staging, Key=llave)["Body"].read()
            registros.extend(
                pl.read_parquet(io.BytesIO(cuerpo)).to_dicts())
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
    ventana = int(config.get("VENTANA_DIAS_ATIPICO", VENTANA_DIAS_ATIPICO))
    s3 = boto3.client("s3")
    bucket = config["BRONZE_BUCKET"]
    staging = config["STAGING_BUCKET"]
    procesados = {"validos": 0, "cuarentena": 0}
    cuarentena_por_fuente = {}
    llaves = evento.get("llaves") or llaves_del_dia(s3, bucket)
    hoy = datetime.now(timezone.utc).date()
    historico = bool((evento or {}).get("historico"))
    historial_por_fuente = {}
    hubo_validos = False
    for clave in llaves:
        metadata = s3.head_object(Bucket=bucket, Key=clave).get("Metadata", {})
        estado = metadata.get("status")
        if estado is not None and str(estado) not in ("200", "206"):
            continue
        cuerpo = s3.get_object(Bucket=bucket, Key=clave)["Body"].read()
        fuente = clave.split("/")[1]
        particion = particion_de_llave(clave)
        fecha_ingesta = fecha_de_particion(clave)
        es_dia_actual = not historico
        ahora_ingesta = metadata.get("ingested-at")
        if not ahora_ingesta:
            ahora_ingesta = (f"{fecha_ingesta.isoformat()}T00:00:00+00:00"
                             if fecha_ingesta else
                             datetime.now(timezone.utc).isoformat())
        fecha_ingesta_dato = (fecha_ingesta.isoformat() if fecha_ingesta
                              else ahora_ingesta[:10])
        if fuente not in historial_por_fuente:
            carpeta_fuente = ("staging" if fuente.startswith("vtex")
                              else "staging_mayorista")
            historial_por_fuente[fuente] = leer_historial(
                s3, staging, carpeta_fuente, fuente, hoy, ventana)
        historial = historial_por_fuente[fuente]
        if fuente.startswith("vtex"):
            try:
                datos = json.loads(cuerpo)
            except (TypeError, ValueError):
                datos = None
            if not isinstance(datos, list):
                print(json.dumps({"evento": "vtex_cuerpo_invalido",
                                  "clave": clave}))
                continue
            tienda = fuente.replace("vtex-", "")
            registros = normalizar_vtex(datos, tienda, ahora_ingesta)
            carpeta = "staging"
        elif fuente.startswith("sisap"):
            mercado = fuente.replace("sisap-", "")
            fecha_dato = fecha_dato_de_llave(clave)
            if fecha_dato is None:
                continue
            registros = normalizar_sisap(
                cuerpo, mercado, fecha_dato, ahora_ingesta)
            carpeta = "staging_mayorista"
            validos, cuarentena = validar_mayorista(
                registros, factor_iqr, min_muestras, historial)
        else:
            continue
        if fuente.startswith("vtex"):
            validos, cuarentena = validar(
                registros, factor_iqr, min_muestras, historial)
        if len(validos) and carpeta == "staging":
            resueltos = validos.filter(
                pl.col("canonical_food_id").is_not_null())
            cuarentena = pl.concat([
                cuarentena,
                validos.filter(pl.col("canonical_food_id").is_null()),
            ])
            validos = resueltos
        if (len(validos) and es_dia_actual and carpeta == "staging"
                and fuente.startswith("vtex")):
            registrar_presentacion(config, validos.to_dicts())
        if len(validos):
            if es_dia_actual:
                hubo_validos = True
                registrar_freshness(s3, config, fuente, fecha_ingesta_dato)
            cuerpo_validos = parquet_en_memoria(validos)
            s3.put_object(
                Bucket=staging,
                Key=(f"{carpeta}/{particion}/{fuente}-"
                     f"{hashlib.sha256(cuerpo_validos).hexdigest()}.parquet"),
                Body=cuerpo_validos,
            )
            procesados["validos"] += len(validos)
        if len(cuarentena):
            cuerpo_cuarentena = parquet_en_memoria(cuarentena)
            s3.put_object(
                Bucket=staging,
                Key=(f"quarantine/{fuente}/{particion}/"
                     f"{hashlib.sha256(cuerpo_cuarentena).hexdigest()}.parquet"),
                Body=cuerpo_cuarentena,
            )
            procesados["cuarentena"] += len(cuarentena)
            cuarentena_por_fuente[fuente] = (
                cuarentena_por_fuente.get(fuente, 0) + len(cuarentena))
    if cuarentena_por_fuente:
        detalle = ", ".join(
            f"{fuente}: {cantidad}"
            for fuente, cantidad in sorted(cuarentena_por_fuente.items()))
        publicar_alerta(
            config, "cuarentena",
            f"{procesados['cuarentena']} registros en cuarentena ({detalle})")
    if hubo_validos:
        registrar_version(config)
    return procesados


def parquet_en_memoria(df: pl.DataFrame) -> bytes:
    destino = io.BytesIO()
    df.write_parquet(destino)
    return destino.getvalue()


def registrar_freshness(s3, config: dict, fuente: str,
                        fecha: str | None = None) -> None:
    tabla_nombre = config.get("DYNAMODB_TABLE")
    if not tabla_nombre:
        return
    ahora = datetime.now(timezone.utc)
    fecha = fecha or ahora.date().isoformat()
    dynamodb = boto3.resource("dynamodb")
    tabla = dynamodb.Table(tabla_nombre)
    tabla.put_item(Item={
        "pk": f"META#freshness#{fuente}",
        "fecha": fecha,
        "expires_at": int(time.time()) + 48 * 3600,
    })


def registrar_version(config: dict) -> None:
    tabla_nombre = config.get("DYNAMODB_TABLE")
    if not tabla_nombre:
        return
    tabla = boto3.resource("dynamodb").Table(tabla_nombre)
    tabla.put_item(Item={
        "pk": "META#version",
        "fecha": "actual",
        "version": datetime.now(timezone.utc).isoformat(),
    })


def publicar_alerta(config: dict, motivo: str, detalle: str) -> None:
    tema = config.get("ALERTS_TOPIC_ARN")
    if not tema:
        return
    try:
        boto3.client("sns").publish(
            TopicArn=tema,
            Subject=f"[silver] {motivo}",
            Message=detalle,
        )
    except Exception as error:
        print(json.dumps({"evento": "alerta_fallida",
                          "motivo": motivo,
                          "tipo": type(error).__name__}))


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
        respuesta = tabla.query(
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": pk},
            ScanIndexForward=False,
            Limit=1,
        )
        items = respuesta.get("Items", [])
        anterior = items[0] if items else None
        if anterior and anterior.get("presentacion") != presentacion:
            publicar_alerta(
                config, "cambio de presentacion",
                f"{canonico} ({sku}): "
                f"{anterior.get('presentacion')} -> {presentacion}")
        tabla.put_item(Item={
            "pk": pk,
            "fecha": datetime.now(timezone.utc).date().isoformat(),
            "presentacion": presentacion,
        })
