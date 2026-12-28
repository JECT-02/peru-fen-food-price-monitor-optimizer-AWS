import hashlib
import json
import math
import time
import unicodedata
from datetime import datetime, timezone

TTL_SEGUNDOS = 24 * 3600
FACTOR_BUCKET = 0.03


def bucket(valor: float, factor: float) -> float:
    if not valor:
        return 0.0
    escala = 10 ** math.floor(math.log10(abs(valor)))
    paso = max(1.0, escala * factor)
    return round(round(valor / paso) * paso, 2)


def bucket_presupuesto(valor: float, factor: float = FACTOR_BUCKET) -> float:
    if not valor:
        return 0.0
    escala = 10 ** math.floor(math.log10(abs(valor)))
    paso = max(1.0, escala * factor)
    return round(math.floor(max(0.0, valor) / paso) * paso, 2)


def bucket_meta(valor: float, operador: str,
                factor: float = FACTOR_BUCKET) -> float:
    if not valor:
        return 0.0
    escala = 10 ** math.floor(math.log10(abs(valor)))
    paso = max(1.0, escala * factor)
    if operador == ">=":
        return round(math.ceil(valor / paso) * paso, 2)
    return round(math.floor(valor / paso) * paso, 2)


PASO_REQUERIMIENTO_MIN = 0.01
FRACCION_PASO_MAX = 0.02


def paso_requerimiento(valor: float) -> float:
    if not valor:
        return PASO_REQUERIMIENTO_MIN
    magnitud = abs(float(valor))
    escala = 10 ** math.floor(math.log10(magnitud))
    paso = max(1.0, escala * FACTOR_BUCKET)
    if paso > magnitud * FRACCION_PASO_MAX:
        paso = max(PASO_REQUERIMIENTO_MIN, escala * 0.01)
    return paso


def bucket_requerimiento(valor: float) -> float:
    if not valor:
        return 0.0
    paso = paso_requerimiento(valor)
    return round(round(float(valor) / paso) * paso, 2)


def bucket_meta_segura(nutriente: str, meta: tuple, requerimientos: dict,
                       pisos_minimos=None, techos=None) -> tuple:
    operador, valor = meta
    ajustado = bucket_meta(float(valor), operador, FACTOR_BUCKET)
    if operador == ">=" and techos and nutriente in techos:
        ajustado = min(ajustado, float(techos[nutriente]))
    if operador == "<=":
        piso = float((pisos_minimos or {}).get(nutriente, 0.0))
        if nutriente == "proteina":
            piso = max(piso, float(requerimientos.get(nutriente, 0.0)))
        if piso > 0:
            ajustado = max(ajustado, piso)
    return operador, ajustado


def banda_segura(valor_bucket: float, factor: float = FACTOR_BUCKET,
                 paso: float | None = None) -> tuple:
    if not valor_bucket:
        return 0.0, 0.0
    if paso is None:
        escala = 10 ** math.floor(math.log10(abs(valor_bucket)))
        paso = max(1.0, escala * factor)
    mitad = paso / 2.0
    return (
        0.9 * (valor_bucket + mitad),
        1.1 * (valor_bucket - mitad),
    )


def normalizar_alergia(texto: str) -> str:
    limpio = unicodedata.normalize("NFKD", texto or "")
    limpio = "".join(c for c in limpio if not unicodedata.combining(c))
    return " ".join(limpio.lower().split())


GRUPOS_ALERGIA = {
    "mani": "mani",
    "manies": "mani",
    "cacahuate": "mani",
    "cacahuates": "mani",
    "cacahuete": "mani",
    "cacahuetes": "mani",
    "leche": "lacteos",
    "leches": "lacteos",
    "lactosa": "lacteos",
    "lacteo": "lacteos",
    "lacteos": "lacteos",
    "queso": "lacteos",
    "quesos": "lacteos",
    "yogur": "lacteos",
    "yogurt": "lacteos",
    "mantequilla": "lacteos",
    "crema de leche": "lacteos",
    "caseina": "lacteos",
    "huevo": "huevo",
    "huevos": "huevo",
    "ovoalbumina": "huevo",
    "gluten": "gluten",
    "trigo": "gluten",
    "harina": "gluten",
    "cebada": "gluten",
    "centeno": "gluten",
    "soya": "soya",
    "soja": "soya",
    "pescado": "pescado",
    "pescados": "pescado",
    "marisco": "mariscos",
    "mariscos": "mariscos",
    "camaron": "mariscos",
    "camarones": "mariscos",
    "cangrejo": "mariscos",
    "molusco": "mariscos",
    "moluscos": "mariscos",
    "crustaceo": "mariscos",
    "crustaceos": "mariscos",
    "fruto seco": "frutos_secos",
    "frutos secos": "frutos_secos",
    "nuez": "frutos_secos",
    "nueces": "frutos_secos",
    "almendra": "frutos_secos",
    "almendras": "frutos_secos",
    "avellana": "frutos_secos",
    "avellanas": "frutos_secos",
    "pistacho": "frutos_secos",
    "pistachos": "frutos_secos",
    "pecana": "frutos_secos",
    "pecanas": "frutos_secos",
    "ajonjoli": "ajonjoli",
    "sesamo": "ajonjoli",
    "sulfito": "sulfitos",
    "sulfitos": "sulfitos",
}


def bucket_alergia(texto: str) -> str:
    normalizado = normalizar_alergia(texto)
    if not normalizado:
        return ""
    if normalizado in GRUPOS_ALERGIA:
        return GRUPOS_ALERGIA[normalizado]
    if normalizado.endswith("s") and len(normalizado) > 3:
        singular = normalizado[:-1]
        if singular in GRUPOS_ALERGIA:
            return GRUPOS_ALERGIA[singular]
    return normalizado


ALIAS_ALERGIA = {
    "lacteos": ("lacteos", "leche", "queso", "yogur", "mantequilla",
                "crema de leche"),
    "gluten": ("gluten", "trigo", "harina", "pan", "fideos", "cebada",
               "centeno"),
    "frutos_secos": ("frutos secos", "nuez", "almendra", "avellana",
                     "pistacho", "pecana"),
    "mariscos": ("marisco", "camaron", "cangrejo", "molusco", "crustaceo"),
    "pescado": ("pescado",),
    "huevo": ("huevo",),
    "mani": ("mani", "cacahuate"),
    "soya": ("soya",),
    "carne": ("carne", "pollo", "pavo", "res", "cerdo", "higado"),
    "carnes": ("carnes", "carne", "pollo", "pavo", "res", "cerdo", "higado"),
}


def expandir_alergia(texto: str) -> tuple:
    canonico = bucket_alergia(texto)
    if not canonico:
        return ()
    terminos = {canonico, normalizar_alergia(texto)}
    terminos.update(ALIAS_ALERGIA.get(canonico, ()))
    return tuple(sorted(t for t in terminos if t))


GRUPOS_ALERGIA_GRUPO = ()
ALIAS_GRUPO_ALERGIA = {
    "cereal": "cereales",
    "cereales": "cereales",
    "verdura": "hortalizas",
    "verduras": "hortalizas",
    "hortaliza": "hortalizas",
    "hortalizas": "hortalizas",
    "fruta": "frutas",
    "frutas": "frutas",
    "legumbre": "legumbres",
    "legumbres": "legumbres",
    "tuberculo": "tuberculos",
    "tuberculos": "tuberculos",
    "raiz": "tuberculos",
    "raices": "tuberculos",
    "aceite": "aceites",
    "aceites": "aceites",
    "azucar": "azucares",
    "azucares": "azucares",
}


def grupos_alergia(texto: str) -> tuple:
    normalizado = normalizar_alergia(texto)
    if normalizado in ALIAS_GRUPO_ALERGIA:
        return (ALIAS_GRUPO_ALERGIA[normalizado],)
    canonico = bucket_alergia(texto)
    if canonico in GRUPOS_ALERGIA_GRUPO:
        return (canonico,)
    return ()


def token_alergias(alergias: tuple) -> list:
    return sorted({
        "a" + hashlib.sha256(bucket_alergia(a).encode()).hexdigest()[:10]
        for a in alergias if bucket_alergia(a)})


def token_exclusiones(exclusiones: tuple) -> list:
    return sorted({
        "e" + hashlib.sha256(normalizar_alergia(e).encode()).hexdigest()[:10]
        for e in exclusiones if normalizar_alergia(e)})


def clave_plan(requerimientos: dict, objetivo: str, metas: dict,
               presupuesto, alergias: tuple, version_precios: str,
               dias: int = 7, ranuras=None, margen_abarrote: float = 0.0,
               perfil: str = "balanceado", pisos_minimos=None,
               techos=None, version_ingesta: str = "",
               exclusiones: tuple = ()) -> str:
    horizonte = dias if dias else 1
    requerimientos_bucket = {
        n: round(bucket_requerimiento(v / horizonte) * horizonte, 2)
        for n, v in requerimientos.items()
    }
    datos = {
        "requerimientos": requerimientos_bucket,
        "objetivo": objetivo,
        "metas": {
            n: list(bucket_meta_segura(
                n, m, requerimientos_bucket, pisos_minimos, techos))
            for n, m in metas.items()
        },
        "presupuesto": (bucket_presupuesto(float(presupuesto))
                        if presupuesto is not None else None),
        "alergias": token_alergias(alergias),
        "exclusiones": token_exclusiones(exclusiones),
        "dias": dias,
        "version_precios": version_precios,
        "version_ingesta": version_ingesta,
        "ranuras": ranuras or [],
        "margen_abarrote": round(float(margen_abarrote or 0.0), 4),
        "perfil": perfil,
        "pisos_minimos": {
            n: round(float(v), 4)
            for n, v in (pisos_minimos or {}).items()
        },
        "techos": {
            n: round(float(v), 4)
            for n, v in (techos or {}).items()
        },
    }
    serializado = json.dumps(datos, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serializado.encode()).hexdigest()


def item_cache(clave: str, canasta: dict) -> dict:
    ahora = int(time.time())
    return {
        "pk": f"CACHE#{clave}",
        "fecha": "actual",
        "canasta": json.dumps(canasta),
        "expires_at": ahora + TTL_SEGUNDOS,
    }
