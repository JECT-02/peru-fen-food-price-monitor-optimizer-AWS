import json
import re
import unicodedata
from pathlib import Path

PATRON_GRANEL = re.compile(r"\bx\s*kg\b", re.IGNORECASE)
PATRON_MULTIPLICADOR = re.compile(
    r"\b(\d+)\s*[xX\u00d7]\s*(\d+(?:[.,]\d+)?)\s*"
    r"(kg|gr|g|lt|lts|litros?|l|ml)\b",
    re.IGNORECASE)
PATRON_KG = re.compile(r"(\d+(?:[.,]\d+)?)\s*kg\b", re.IGNORECASE)
PATRON_G = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:gr|g)\b", re.IGNORECASE)
PATRON_L = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:lt|lts|litros?|l)\b", re.IGNORECASE)
PATRON_ML = re.compile(r"(\d+(?:[.,]\d+)?)\s*ml\b", re.IGNORECASE)
PATRON_PAQUETE = re.compile(r"(?:paquete|pack)\s*(?:x\s*)?(\d+)\s*un", re.IGNORECASE)
PATRON_DOCENA = re.compile(r"\bdocena\b", re.IGNORECASE)
PATRON_CUENTA = re.compile(
    r"(?:x\s*)?(\d+)\s*(?:unidades|unidad|unid|und|un)\b", re.IGNORECASE)
PATRON_UNIDAD = re.compile(
    r"\bx\s*(?:unidades|unidad|unid|und|un)\b", re.IGNORECASE)
PATRON_ATADO = re.compile(r"\batado\b", re.IGNORECASE)
PATRON_PREFIJO_PACK = re.compile(
    r"\b(twopack|tripack|duopack|sixpack)\b", re.IGNORECASE)
MULTIPLICADOR_PACK = {
    "twopack": 2,
    "duopack": 2,
    "tripack": 3,
    "sixpack": 6,
}


def extraer_peso(texto: str) -> tuple:
    if PATRON_GRANEL.search(texto):
        return 1.0, "kg"
    multiplicador = PATRON_MULTIPLICADOR.search(texto)
    if multiplicador:
        cantidad = int(multiplicador.group(1))
        valor = float(multiplicador.group(2).replace(",", "."))
        unidad = multiplicador.group(3).lower()
        if unidad == "kg":
            return cantidad * valor, "kg"
        if unidad in ("g", "gr"):
            return cantidad * valor / 1000.0, "kg"
        if unidad == "ml":
            return cantidad * valor / 1000.0, "L"
        return cantidad * valor, "L"
    encontrado = PATRON_KG.search(texto)
    if encontrado:
        return float(encontrado.group(1).replace(",", ".")), "kg"
    encontrado = PATRON_G.search(texto)
    if encontrado:
        return float(encontrado.group(1).replace(",", ".")) / 1000.0, "kg"
    encontrado = PATRON_L.search(texto)
    if encontrado:
        return float(encontrado.group(1).replace(",", ".")), "L"
    encontrado = PATRON_ML.search(texto)
    if encontrado:
        return float(encontrado.group(1).replace(",", ".")) / 1000.0, "L"
    return None, None


def extraer_paquete(texto: str) -> int | None:
    encontrado = PATRON_PAQUETE.search(texto)
    return int(encontrado.group(1)) if encontrado else None


def extraer_unidades(texto: str) -> tuple:
    if PATRON_DOCENA.search(texto):
        return 12, "docena"
    encontrado = PATRON_CUENTA.search(texto)
    if encontrado:
        return int(encontrado.group(1)), "unidad"
    if PATRON_UNIDAD.search(texto):
        return 1, "unidad"
    return None, None


def _sin_tildes(texto: str) -> str:
    separado = unicodedata.normalize("NFKD", texto or "")
    limpio = "".join(c for c in separado if not unicodedata.combining(c))
    return " ".join(limpio.lower().split())


def cargar_factores() -> list:
    base = Path(__file__).resolve().parent
    for candidata in (base / "data" / "factores_conversion.json",
                      base.parent / "data" / "factores_conversion.json"):
        if candidata.is_file():
            datos = json.loads(candidata.read_text(encoding="utf-8"))
            return datos.get("productos", [])
    return []


def factor_conversion(nombre: str, tipo: str) -> dict | None:
    normalizado = _sin_tildes(nombre)
    for producto in cargar_factores():
        if not any(_sin_tildes(termino) in normalizado
                   for termino in producto.get("terminos", [])):
            continue
        if tipo == "atado" and producto.get("gramos_por_atado"):
            return producto
        if producto.get("gramos_por_unidad"):
            return producto
    return None


def clasificar(nombre: str, presentacion: str,
               unidad_venta: str | None = None) -> dict:
    unidad_venta = str(unidad_venta or "").strip().lower()
    if unidad_venta in ("kg", "kgs", "kilo", "kilos"):
        return {
            "tipo": "a_granel",
            "peso": 1.0,
            "unidad_peso": "kg",
            "numero_unidades": None,
            "paquete": None,
        }
    if unidad_venta in ("l", "lt", "lts", "litro", "litros"):
        return {
            "tipo": "a_granel",
            "peso": 1.0,
            "unidad_peso": "L",
            "numero_unidades": None,
            "paquete": None,
        }
    texto = f"{nombre} {presentacion or ''}"
    peso, unidad = extraer_peso(texto)
    prefijo = PATRON_PREFIJO_PACK.search(texto)
    multiplicador_pack = (
        MULTIPLICADOR_PACK[prefijo.group(1).lower()]
        if prefijo else None
    )
    if peso is not None and multiplicador_pack:
        peso = round(peso * multiplicador_pack, 3)
    paquete = extraer_paquete(texto)
    numero, clase_unidad = extraer_unidades(texto)
    es_atado = bool(PATRON_ATADO.search(texto))
    if peso is not None and (numero is not None or paquete is not None):
        unidades = paquete or numero
        peso = round(peso * unidades, 3)
        tipo = "paquete"
        numero = unidades
    elif peso is not None:
        if multiplicador_pack:
            tipo = "paquete"
        elif PATRON_GRANEL.search(texto):
            tipo = "a_granel"
        else:
            tipo = "peso_fijo"
    elif es_atado:
        tipo = "atado"
        numero, clase_unidad = None, None
    elif numero is not None:
        tipo = "docena" if clase_unidad == "docena" else "paquete_unidades"
    elif paquete is not None:
        tipo = "paquete_unidades"
        numero = paquete
    else:
        tipo = "indefinido"
    if peso is None:
        factor = factor_conversion(nombre, tipo)
        if factor:
            if tipo == "atado" and factor.get("gramos_por_atado"):
                peso = factor["gramos_por_atado"] / 1000.0
            else:
                unidades = numero if numero else 1
                if tipo == "indefinido":
                    unidades = 1
                peso = (unidades * factor["gramos_por_unidad"]) / 1000.0
            unidad = "kg"
    return {
        "tipo": tipo,
        "peso": peso,
        "unidad_peso": unidad,
        "numero_unidades": numero,
        "paquete": paquete,
    }
