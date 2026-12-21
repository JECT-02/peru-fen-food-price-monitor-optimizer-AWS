import json

from src.solver import resolver


def handler(evento, contexto) -> dict:
    cuerpo = evento if isinstance(evento, dict) else json.loads(evento)
    return resolver(
        cuerpo["alimentos"],
        cuerpo["requerimientos"],
        cuerpo["perfil"],
        presupuesto=cuerpo.get("presupuesto"),
        alergias=tuple(cuerpo.get("alergias", ())),
        cortes=tuple(tuple(corte) for corte in cuerpo.get("cortes_variedad", ())),
        margen_abarrote=float(cuerpo.get("margen_abarrote", 0.0)),
        escala_hogar=float(cuerpo.get("escala_hogar", 1.0)),
    )
