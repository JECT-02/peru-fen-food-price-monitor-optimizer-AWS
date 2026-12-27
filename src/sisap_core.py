import re
from html import unescape
from urllib.parse import quote

VARIABLES = ["precio_max", "precio_prom", "precio_min"]
CLAVES_PRECIO = {"precio_max": "max", "precio_prom": "prom", "precio_min": "min"}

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


def quitar_tildes(texto: str) -> str:
    mapa = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n"}
    return "".join(mapa.get(c, c) for c in texto.lower())


def limpiar(celda: str) -> str:
    texto = PATRON_ETIQUETA.sub("", celda)
    texto = unescape(texto).replace("\xa0", " ")
    return " ".join(texto.split())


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


def convertir(valor: str) -> float | None:
    limpio = valor.replace(",", "").replace("S/", "").strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?", limpio):
        return None
    return float(limpio)


def construir_cuerpo(mercado: str, fecha_texto: str) -> str:
    datos = [
        ("__ajax_carga_final", "consulta"),
        ("consultar", "consultar"),
        ("periodicidad", "dia"),
        ("fecha", fecha_texto),
        ("mercado", mercado),
        ("anios", fecha_texto.split("/")[2]),
        ("meses", fecha_texto.split("/")[1]),
        ("semanas", "1"),
        ("productosHidden", "NA"),
        ("productoHidden", "NA"),
        ("procedencias", ""),
    ]
    for variable in VARIABLES:
        datos.append(("variables[]", variable))
    for nombre, codigo in CODIGOS.items():
        datos.append(("productos[]", codigo))
    return "&".join(
        f"{quote(str(clave), safe='[]')}={quote(str(valor), safe=' ')}"
        for clave, valor in datos
    )


def esquema_inesperado(html_respuesta: str) -> bool:
    if not isinstance(html_respuesta, str) or not html_respuesta.strip():
        return False
    filas = PATRON_FILA.findall(html_respuesta)
    if not filas:
        return False
    for atributos, contenido in filas:
        if "encabezado" not in atributos:
            continue
        textos = [
            quitar_tildes(celda["texto"].lower())
            for celda in celdas_de(contenido) if celda["numero"]
        ]
        if any(
            variable.replace("precio_", "") in texto
            for variable in CLAVES_PRECIO
            for texto in textos
        ):
            return False
    return True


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
