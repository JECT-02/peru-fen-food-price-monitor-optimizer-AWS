import hashlib
import json
import math
import time
import unicodedata
from datetime import datetime, timezone

TTL_SEGUNDOS = 24 * 3600
FACTOR_BUCKET = 0.07


def bucket(valor: float, factor: float) -> float:
    if not valor:
        return 0.0
    escala = 10 ** math.floor(math.log10(abs(valor)))
    paso = max(1.0, escala * factor)
    return round(round(valor / paso) * paso, 2)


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


def token_alergias(alergias: tuple) -> list:
    return sorted({
        "a" + hashlib.sha256(bucket_alergia(a).encode()).hexdigest()[:10]
        for a in alergias if bucket_alergia(a)})


def clave_plan(requerimientos: dict, objetivo: str, metas: dict,
               presupuesto, alergias: tuple, version_precios: str,
               dias: int = 7, ranuras=None, margen_abarrote: float = 0.0,
               perfil: str = "balanceado", pisos_minimos=None,
               techos=None, version_ingesta: str = "") -> str:
    datos = {
        "requerimientos": {
            n: bucket(v, FACTOR_BUCKET) for n, v in requerimientos.items()
        },
        "objetivo": objetivo,
        "metas": {
            n: [m[0], bucket(m[1], FACTOR_BUCKET)]
            for n, m in metas.items()
        },
        "presupuesto": (bucket(float(presupuesto), FACTOR_BUCKET)
                        if presupuesto is not None else None),
        "alergias": token_alergias(alergias),
        "dias": dias,
        "version_precios": version_precios,
        "version_ingesta": version_ingesta,
        "ranuras": ranuras or [],
        "margen_abarrote": round(float(margen_abarrote or 0.0), 4),
        "perfil": perfil,
        "pisos_minimos": {
            n: round(float(v), 2) for n, v in (pisos_minimos or {}).items()
        },
        "techos": {
            n: round(float(v), 2) for n, v in (techos or {}).items()
        },
    }
    serializado = json.dumps(datos, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serializado.encode()).hexdigest()


def item_cache(clave: str, canasta: dict) -> dict:
    ahora = int(time.time())
    return {
        "pk": f"CACHE#{clave}",
        "fecha": datetime.now(timezone.utc).date().isoformat(),
        "canasta": json.dumps(canasta),
        "expires_at": ahora + TTL_SEGUNDOS,
    }
