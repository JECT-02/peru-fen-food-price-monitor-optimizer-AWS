import hashlib
import json
import time
from datetime import date

TTL_SEGUNDOS = 24 * 3600
FACTOR_BUCKET = 0.07


def bucket(valor: float, factor: float) -> float:
    paso = max(1.0, valor * factor)
    return round(round(valor / paso) * paso, 2)


def token_alergias(alergias: tuple) -> list:
    return sorted(
        "a" + hashlib.sha256(a.lower().strip().encode()).hexdigest()[:10]
        for a in alergias if a and a.strip())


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
        "fecha": date.today().isoformat(),
        "canasta": json.dumps(canasta),
        "expira_en": ahora + TTL_SEGUNDOS,
    }
