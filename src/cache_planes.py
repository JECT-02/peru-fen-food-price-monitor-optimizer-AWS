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


def token_alergias(alergias: tuple) -> list:
    return sorted({
        "a" + hashlib.sha256(normalizar_alergia(a).encode()).hexdigest()[:10]
        for a in alergias if normalizar_alergia(a)})


def clave_plan(requerimientos: dict, objetivo: str, metas: dict,
               presupuesto, alergias: tuple, version_precios: str,
               dias: int = 7) -> str:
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
                        if presupuesto else None),
        "alergias": token_alergias(alergias),
        "dias": dias,
        "version_precios": version_precios,
    }
    serializado = json.dumps(datos, sort_keys=True)
    return hashlib.sha256(serializado.encode()).hexdigest()


def item_cache(clave: str, canasta: dict) -> dict:
    ahora = int(time.time())
    return {
        "pk": f"CACHE#{clave}",
        "fecha": datetime.now(timezone.utc).date().isoformat(),
        "canasta": json.dumps(canasta),
        "expires_at": ahora + TTL_SEGUNDOS,
    }
