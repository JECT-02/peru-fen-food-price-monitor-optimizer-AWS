import re
import sys
import hashlib
import random
import time
from datetime import datetime, timedelta, timezone, date
from html import unescape
from urllib.parse import quote
from zoneinfo import ZoneInfo
from pathlib import Path

import httpx
from dotenv import load_dotenv

from src.db import conectar, requerir

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

LIMA = ZoneInfo("America/Lima")
VARIABLES = ["precio_max", "precio_prom", "precio_min"]
CLAVES_PRECIO = {"precio_max": "max", "precio_prom": "prom", "precio_min": "min"}


def mercados_configurados() -> list:
    return [m.strip() for m in requerir("SISAP_MERCADOS").split(",")]


def pausa() -> None:
    minimo = float(requerir("INGESTA_JITTER_MIN"))
    maximo = float(requerir("INGESTA_JITTER_MAX"))
    time.sleep(random.uniform(minimo, maximo))

CODIGOS = {
    "Aceite": "1001",
    "Aji Fresco": "0202",
    "Ajo": "0204",
    "Apio": "0207",
    "Arroz": "0401",
    "Arveja grano verde": "0301",
    "Azucar comercial": "1005",
    "Beterraga": "0209",
    "Camote": "0101",
    "Cebolla": "0212",
    "Choclo": "0403",
    "Espinaca": "0217",
    "Fideos": "1010",
    "Frijol grano seco": "0501",
    "Garbanzo grano seco": "0502",
    "Haba grano verde": "0303",
    "Harina": "1011",
    "Huevos": "1105",
    "Leche": "1104",
    "Lechuga": "0220",
    "Lenteja grano seco": "0504",
    "Limon": "0611",
    "Mango": "0615",
    "Manzana": "0617",
    "Naranja": "0622",
    "Olluco": "0102",
    "Palta": "0626",
    "Papa": "0104",
    "Platano": "0629",
    "Pollo": "1301",
    "Quinua": "0405",
    "Tomate": "0228",
    "Vainita": "0229",
    "Yuca": "0105",
    "Zanahoria": "0230",
    "Zapallo": "0231",
    "Cafe": "0902",
}

PATRON_FILA = re.compile(r"<tr([^>]*)>(.*?)</tr>", re.S)
PATRON_CELDA = re.compile(r"<td([^>]*)>(.*?)</td>", re.S)
PATRON_NUMERO = re.compile(r'class\s*=\s*"?numero', re.I)
PATRON_ETIQUETA = re.compile(r"<[^>]+>")


def limpiar(celda: str) -> str:
    texto = PATRON_ETIQUETA.sub("", celda)
    texto = unescape(texto).replace("\xa0", " ")
    return " ".join(texto.split())


def quitar_tildes(texto: str) -> str:
    mapa = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n"}
    return "".join(mapa.get(c, c) for c in texto.lower())


def celdas_de(fila_html: str) -> list:
    resultado = []
    for atributos, contenido in PATRON_CELDA.findall(fila_html):
        resultado.append(
            {
                "texto": limpiar(contenido),
                "numero": bool(PATRON_NUMERO.search(atributos)),
            }
        )
    return resultado


def parsear_tabla(html_respuesta: str) -> list:
    registros = []
    columnas = []
    producto = None
    for atributos, contenido in PATRON_FILA.findall(html_respuesta):
        fila_html = contenido
        celdas = celdas_de(fila_html)
        if not celdas:
            continue
        if "encabezado" in atributos:
            columnas = []
            for celda in celdas:
                if not celda["numero"]:
                    continue
                texto = quitar_tildes(celda["texto"].lower())
                for variable, clave in CLAVES_PRECIO.items():
                    if variable.replace("precio_", "") in texto:
                        columnas.append(clave)
                        break
            continue
        textos = [c["texto"] for c in celdas if not c["numero"]]
        numeros = [c["texto"] for c in celdas if c["numero"]]
        if len(textos) >= 2:
            producto = textos[0]
            variedad = textos[1]
        elif len(textos) == 1:
            variedad = textos[0]
        else:
            variedad = None
        if variedad is None or not columnas:
            continue
        precios = {"max": None, "prom": None, "min": None}
        for indice, valor in enumerate(numeros[: len(columnas)]):
            precios[columnas[indice]] = convertir(valor)
        registros.append(
            {
                "producto_sisap": producto or variedad,
                "variedad": variedad if producto else None,
                **precios,
            }
        )
    return registros


def convertir(valor: str) -> float | None:
    limpio = valor.replace(",", "").replace("S/", "").strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?", limpio):
        return None
    return float(limpio)


def registrar_bronze(cn, mercado, fecha, respuesta, intento, error) -> int:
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
        "MIDAGRI", f"sisap-{mercado}", requerir("SISAP_URL"), f"mayorista-dia-{fecha}",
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


def consultar(cliente, mercado, fecha) -> dict:
    datos = [
        ("__ajax_carga_final", "consulta"),
        ("consultar", "consultar"),
        ("periodicidad", "dia"),
        ("fecha", fecha),
        ("mercado", mercado),
        ("anios", fecha.split("/")[2]),
        ("meses", fecha.split("/")[1]),
        ("semanas", "1"),
        ("productosHidden", "NA"),
        ("productoHidden", "NA"),
        ("procedencias", ""),
    ]
    for variable in VARIABLES:
        datos.append(("variables[]", variable))
    for nombre, codigo in CODIGOS.items():
        datos.append(("productos[]", codigo))
    cuerpo = "&".join(f"{quote(str(k), safe='[]')}={quote(str(v), safe=' ')}" for k, v in datos)
    reintentos = int(requerir("INGESTA_REINTENTOS"))
    tiempo = float(requerir("INGESTA_TIMEOUT"))
    respuesta = None
    error = None
    for intento in range(1, reintentos + 1):
        try:
            respuesta = cliente.post(
                requerir("SISAP_URL"),
                content=cuerpo,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "User-Agent": requerir("INGESTA_USER_AGENT"),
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
