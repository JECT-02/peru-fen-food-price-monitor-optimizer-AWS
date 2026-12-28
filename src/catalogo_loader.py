import json
import time
from decimal import Decimal
from pathlib import Path

import boto3

TTL_NUTRI_SEGUNDOS = 7 * 24 * 3600


def cargar_catalogo(evento: dict) -> dict:
    if isinstance(evento.get("catalogo"), dict):
        return evento["catalogo"]
    base = Path(__file__).resolve().parent
    for candidata in (base / "data" / "catalogo_nutricional.json",
                      base.parent / "data" / "catalogo_nutricional.json"):
        if candidata.is_file():
            return json.loads(candidata.read_text(encoding="utf-8"))
    raise FileNotFoundError("catalogo_nutricional.json")


def _dynamo(valor):
    if isinstance(valor, dict):
        return {k: _dynamo(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_dynamo(v) for v in valor]
    if isinstance(valor, float):
        return Decimal(str(valor))
    return valor


def handler(evento, contexto) -> dict:
    catalogo = cargar_catalogo(evento)
    tabla = boto3.resource("dynamodb").Table(evento["tabla"])
    expires_at = int(time.time()) + TTL_NUTRI_SEGUNDOS
    escritos = 0
    for entrada in catalogo["alimentos"]:
        item = {
            "pk": f"NUTRI#{entrada['nombre']}",
            "fecha": "actual",
            "expires_at": expires_at,
            "composicion": entrada["nutrientes"],
            "grupo": entrada["grupo"],
            "desperdicio": entrada.get("desperdicio", 0.0),
            "rendimiento_coccion": entrada.get("rendimiento_coccion"),
            "porcion_minima_g": entrada.get("porcion_minima_g"),
            "porcion_maxima_g": entrada.get("porcion_maxima_g"),
            "estado_limites": entrada.get("estado_limites", "propuesto"),
        }
        tabla.put_item(Item={k: _dynamo(v) for k, v in item.items()
                             if v is not None})
        escritos += 1
    return {"escritos": escritos}
