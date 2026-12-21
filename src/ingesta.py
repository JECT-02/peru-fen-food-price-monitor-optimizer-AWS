import base64
import hashlib
import json
import random
import time
from datetime import datetime, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from pathlib import Path

from src.catalogo import FALLBACKS, PRODUCTO_CLASE, TERMINOS, tiendas_url
from src.db import conectar, requerir

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

LIMA = ZoneInfo("America/Lima")


def cabeceras() -> dict:
    return {
        "Accept": "application/json",
        "User-Agent": requerir("INGESTA_USER_AGENT"),
    }


def entero(nombre: str) -> int:
    return int(requerir(nombre))


def decimal(nombre: str) -> float:
    return float(requerir(nombre))


def booleano(nombre: str) -> bool:
    return requerir(nombre).lower() == "yes"


def parametros() -> dict:
    return {
        "tiendas": [t.strip() for t in requerir("INGESTA_TIENDAS").split(",")],
        "resultados": entero("INGESTA_RESULTADOS"),
        "jitter_min": decimal("INGESTA_JITTER_MIN"),
        "jitter_max": decimal("INGESTA_JITTER_MAX"),
        "reintentos": entero("INGESTA_REINTENTOS"),
        "timeout": decimal("INGESTA_TIMEOUT"),
        "solo_faltantes": booleano("INGESTA_SOLO_FALTANTES"),
    }


def quitar_tildes(texto: str) -> str:
    mapa = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n"}
    return "".join(mapa.get(c, c) for c in texto.lower())


def leer_productos(cn) -> list:
    cursor = cn.cursor()
    cursor.execute("SELECT producto_id, nombre_canonico FROM dbo.producto ORDER BY producto_id")
    return cursor.fetchall()


def productos_con_precio(cn) -> set:
    cursor = cn.cursor()
    cursor.execute("SELECT DISTINCT producto_id FROM dbo.producto_precio")
    return {fila[0] for fila in cursor.fetchall()}


def canal_de_token(token: str) -> str | None:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        datos = json.loads(base64.urlsafe_b64decode(payload))["data"]
        return str(datos.get("salesChannel"))
    except Exception:
        return None


def en_clase(producto: dict, clases: list) -> bool:
    from src.catalogo import CLASE_CATEGORIAS
    categorias = quitar_tildes(" ".join(producto.get("categories") or []))
    for clase in clases:
        if any(palabra in categorias for palabra in CLASE_CATEGORIAS[clase]):
            return True
    return False


def puntaje(nombre_producto: str, nombre_canonico: str) -> int:
    normalizado = quitar_tildes(nombre_producto)
    palabras = quitar_tildes(nombre_canonico).split()
    puntos = sum(1 for palabra in palabras if palabra in normalizado)
    if puntos and normalizado.startswith(palabras[0]):
        puntos += 1
    return puntos


def mejor_producto(productos: list, nombre_canonico: str, clases: list) -> dict | None:
    candidatos = []
    for indice, producto in enumerate(productos):
        if clases and not en_clase(producto, clases):
            continue
        puntos = puntaje(producto.get("productName", ""), nombre_canonico)
        if puntos:
            candidatos.append((-puntos, indice, producto))
    if not candidatos:
        return None
    return sorted(candidatos)[0][2]


def registrar_bronze(cn, cadena, url, termino, inicio, respuesta, intento, error) -> int:
    fecha_lima = datetime.now(LIMA)
    fecha_utc = datetime.now(timezone.utc)
    duracion_ms = int((datetime.now() - inicio).total_seconds() * 1000)
    codigo = None
    tamano = 0
    hash_sha = hashlib.sha256(b"").hexdigest()
    crudo = None
    if respuesta is not None:
        codigo = respuesta.status_code
        contenido = respuesta.content
        tamano = len(contenido)
        hash_sha = hashlib.sha256(contenido).hexdigest()
        crudo = contenido.decode("utf-8", errors="replace")
    cursor = cn.cursor()
    cursor.execute(
        "INSERT INTO dbo.consulta_bronze "
        "(fuente, cadena, url_consulta, termino_busqueda, fecha_hora_consulta, "
        "fecha_hora_utc, duracion_ms, codigo_http, intento, hash_sha256, tamano_bytes, "
        "mensaje_error, respuesta_cruda, archivo_binario) "
        "OUTPUT INSERTED.consulta_id VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        "VTEX", cadena, url, termino, fecha_lima.replace(tzinfo=None),
        fecha_utc.replace(tzinfo=None), duracion_ms, codigo, intento, hash_sha,
        tamano, error, crudo, None,
    )
    return cursor.fetchval()


def registrar_precio(cn, consulta_id, producto_id, encontrado, item, oferta, vendedor, canal) -> None:
    cursor = cn.cursor()
    cursor.execute(
        "INSERT INTO dbo.producto_precio "
        "(consulta_id, producto_id, producto_encontrado, presentacion, sku, ean, "
        "precio_actual, precio_normal, unidad_medida, multiplicador, vendedor, "
        "disponible, canal_ventas, fecha_hora_consulta) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        consulta_id, producto_id, encontrado,
        item.get("name"), item.get("referenceCode"), item.get("ean"),
        oferta.get("Price"), oferta.get("ListPrice"),
        item.get("measurementUnit"), item.get("unitMultiplier"),
        vendedor, oferta.get("Availablity"), canal,
        datetime.now(LIMA).replace(tzinfo=None),
    )


def obtener_datos(cn, producto_id, nombre, cliente, cadena, base, config) -> dict:
    resultado = {"estado": "sin datos", "producto": None}
    terminos = [TERMINOS[nombre]]
    if nombre in FALLBACKS:
        terminos.append(FALLBACKS[nombre])
    clases = PRODUCTO_CLASE[nombre]
    for termino in terminos:
        url = (
            f"{base}/api/catalog_system/pub/products/search"
            f"?ft={quote(termino)}&_from=0&_to={config['resultados']}"
        )
        respuesta = None
        error = None
        intento_final = 0
        for intento in range(1, config["reintentos"] + 1):
            inicio = datetime.now()
            try:
                respuesta = cliente.get(url, headers=cabeceras(), timeout=config["timeout"])
                intento_final = intento
                if respuesta.status_code in (200, 206):
                    error = None
                    break
                error = f"codigo_http={respuesta.status_code}"
            except httpx.HTTPError as excepcion:
                error = str(excepcion)
                intento_final = intento
            time.sleep(2 ** intento)
        consulta_id = registrar_bronze(cn, cadena, url, termino,
                                       inicio, respuesta, intento_final, error)
        if respuesta is None or respuesta.status_code not in (200, 206):
            continue
        try:
            lista = respuesta.json()
        except json.JSONDecodeError:
            continue
        elegido = mejor_producto(lista, nombre, clases)
        if elegido is None:
            continue
        item = (elegido.get("items") or [{}])[0]
        vendedor = (item.get("sellers") or [{}])[0]
        oferta = vendedor.get("commertialOffer") or {}
        token = oferta.get("PriceToken", "")
        canal = canal_de_token(token) if token else None
        registrar_precio(cn, consulta_id, producto_id,
                         elegido.get("productName", ""), item, oferta,
                         vendedor.get("sellerName"), canal)
        resultado = {"estado": "ok", "producto": elegido.get("productName")}
        break
    return resultado


def main() -> None:
    config = parametros()
    cn = conectar()
    seleccionados = leer_productos(cn)
    if config["solo_faltantes"]:
        con_precio = productos_con_precio(cn)
        seleccionados = [(pid, nombre) for pid, nombre in seleccionados if pid not in con_precio]
    print(f"productos a procesar: {len(seleccionados)} | tiendas: {config['tiendas']}")
    total = {"ok": 0, "sin datos": 0}
    urls = tiendas_url(config["tiendas"])
    with httpx.Client(follow_redirects=True) as cliente:
        for producto_id, nombre in seleccionados:
            for cadena in config["tiendas"]:
                if cadena not in urls:
                    raise RuntimeError(f"Tienda sin URL configurada: {cadena}")
                base = urls[cadena]
                resultado = obtener_datos(cn, producto_id, nombre, cliente, cadena, base, config)
                total[resultado["estado"]] = total.get(resultado["estado"], 0) + 1
                print(f"  {cadena}: {nombre} -> {resultado['estado']} {resultado['producto'] or ''}")
                cn.commit()
                time.sleep(random.uniform(config["jitter_min"], config["jitter_max"]))
    print(f"resumen: {total}")
    cn.close()


if __name__ == "__main__":
    main()
