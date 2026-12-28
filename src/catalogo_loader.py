import json
from datetime import datetime, timezone
from pathlib import Path

import boto3


def cargar_catalogo(evento: dict) -> dict:
    if isinstance(evento.get("catalogo"), dict):
        return evento["catalogo"]
    base = Path(__file__).resolve().parent
    for candidata in (base / "data" / "catalogo_nutricional.json",
                      base.parent / "data" / "catalogo_nutricional.json"):
        if candidata.is_file():
            return json.loads(candidata.read_text(encoding="utf-8"))
    raise FileNotFoundError("catalogo_nutricional.json")


def handler(evento, contexto) -> dict:
    catalogo = cargar_catalogo(evento)
    tabla = boto3.resource("dynamodb").Table(evento["tabla"])
    fecha = datetime.now(timezone.utc).date().isoformat()
    escritos = 0
    for entrada in catalogo["alimentos"]:
        tabla.put_item(Item={
            "pk": f"NUTRI#{entrada['nombre']}",
            "fecha": fecha,
            "composicion": entrada["nutrientes"],
            "grupo": entrada["grupo"],
            "desperdicio": entrada.get("desperdicio", 0.0),
            "rendimiento_coccion": entrada.get("rendimiento_coccion"),
            "porcion_minima_g": entrada.get("porcion_minima_g"),
            "porcion_maxima_g": entrada.get("porcion_maxima_g"),
            "estado_limites": entrada.get("estado_limites", "propuesto"),
        })
        escritos += 1
    return {"escritos": escritos}
