import json

import boto3


def handler(evento, contexto) -> dict:
    catalogo = evento["catalogo"]
    tabla = boto3.resource("dynamodb").Table(evento["tabla"])
    escritos = 0
    for entrada in catalogo["alimentos"]:
        tabla.put_item(Item={
            "pk": f"NUTRI#{entrada['nombre']}",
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
