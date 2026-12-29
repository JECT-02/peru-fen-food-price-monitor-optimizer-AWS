import json
from pathlib import Path

RUTA_CAPACIDADES = (Path(__file__).resolve().parents[1] / "data"
                    / "capacidades_optimizador.json")


def cargar_capacidades(ruta=None) -> dict:
    ruta = Path(ruta) if ruta is not None else RUTA_CAPACIDADES
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, dict):
        raise ValueError("catalogo de capacidades invalido")
    if not isinstance(datos.get("objetivos"), dict) or not datos["objetivos"]:
        raise ValueError("catalogo de capacidades sin objetivos")
    if not isinstance(datos.get("operaciones"), list) or not datos["operaciones"]:
        raise ValueError("catalogo de capacidades sin operaciones")
    return datos


def operaciones_validas(catalogo: dict) -> set:
    return {
        operacion.get("id")
        for operacion in catalogo.get("operaciones", [])
        if isinstance(operacion, dict) and operacion.get("id")
    }


def texto_capacidades(catalogo: dict | None = None) -> str:
    if catalogo is None:
        catalogo = cargar_capacidades()
    objetivos = "; ".join(
        f"{clave}: {descripcion}"
        for clave, descripcion in catalogo["objetivos"].items()
    )
    operaciones = "; ".join(
        f"{operacion['id']}: {operacion.get('descripcion', '')}"
        for operacion in catalogo["operaciones"]
    )
    regla_metas = catalogo.get("metas", {}).get("regla", "")
    return (
        f"<capacidades_optimizador version=\"{catalogo.get('version', '')}\">"
        f"El optimizador siempre minimiza el costo. Objetivos permitidos: "
        f"{objetivos}. Operaciones que puedes reflejar: {operaciones}. "
        f"{regla_metas} Si el usuario pide algo fuera de este catalogo, "
        "dilo en una oracion y ofrece la alternativa mas cercana del catalogo."
        "</capacidades_optimizador>"
    )
