import hashlib
import json
import time
from datetime import date

TTL_SEGUNDOS = 24 * 3600
FACTOR_BUCKET = 0.07


def bucket(valor: float, factor: float) -> float:
    paso = max(1.0, valor * factor)
    return round(round(valor / paso) * paso, 2)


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
        "presupuesto": round(float(presupuesto), 0) if presupuesto else None,
        "alergias": sorted(alergias),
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
