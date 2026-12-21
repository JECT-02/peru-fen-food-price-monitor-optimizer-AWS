import hashlib
import json
import time

TTL_SEGUNDOS = 24 * 3600
BUCKETES = {
    "kcal": 0.07, "proteina": 0.07, "grasa": 0.07, "carbohidrato": 0.07,
    "hierro": 0.07, "calcio": 0.07, "vitamina_a": 0.07, "vitamina_c": 0.07,
}


def bucket(valor: float, factor: float) -> float:
    paso = max(1.0, valor * factor)
    return round(round(valor / paso) * paso, 2)


def clave_plan(requerimientos: dict, perfil: str, presupuesto,
               alergias: tuple, version_precios: str) -> str:
    datos = {
        "requerimientos": {
            n: bucket(v, factor)
            for n, v in requerimientos.items()
            if (factor := BUCKETES.get(n))
        },
        "perfil": perfil,
        "presupuesto": round(float(presupuesto), 0) if presupuesto else None,
        "alergias": sorted(alergias),
        "version_precios": version_precios,
    }
    serializado = json.dumps(datos, sort_keys=True)
    return hashlib.sha256(serializado.encode()).hexdigest()


def item_cache(clave: str, canasta: dict) -> dict:
    ahora = int(time.time())
    return {
        "pk": f"CACHE#{clave}",
        "canasta": json.dumps(canasta),
        "expira_en": ahora + TTL_SEGUNDOS,
    }
