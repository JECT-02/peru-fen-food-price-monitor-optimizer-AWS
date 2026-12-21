import json
from pathlib import Path

MINIMO_COINCIDENCIAS = 3


def cargar_recetario(ruta: Path) -> list:
    return json.loads(ruta.read_text(encoding="utf-8"))["recetas"]


def filtrar_por_ingredientes(recetas: list, canasta: list,
                             minimo: int = MINIMO_COINCIDENCIAS) -> list:
    disponibles = {a["nombre"].lower() for a in canasta if a.get("gramos", 0) > 0}
    resultado = []
    for receta in recetas:
        coincidencias = sum(
            1 for ingrediente in receta["ingredientes"]
            if ingrediente.lower() in disponibles
        )
        if coincidencias >= minimo:
            resultado.append({**receta, "coincidencias": coincidencias})
    return sorted(resultado, key=lambda r: -r["coincidencias"])
