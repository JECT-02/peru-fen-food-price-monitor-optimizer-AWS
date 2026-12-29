import json
import unicodedata
from pathlib import Path

COMIDAS = ("Desayuno", "Almuerzo", "Cena")
ALMIDONES = {"tuberculos", "cereales"}
PROTEINAS = {"proteina_animal", "lacteos_huevos", "legumbres"}
MAX_ALIMENTOS_COMIDA = 5
MAX_VERDURAS_COMIDA = 2

PREFERENCIAS = {
    "tuberculos": ("Almuerzo", "Cena", "Desayuno"),
    "cereales": ("Almuerzo", "Cena", "Desayuno"),
    "legumbres": ("Almuerzo", "Cena", "Desayuno"),
    "proteina_animal": ("Almuerzo", "Cena", "Desayuno"),
    "lacteos_huevos": ("Desayuno", "Cena", "Almuerzo"),
    "frutas": ("Desayuno", "Cena", "Almuerzo"),
    "verduras": ("Almuerzo", "Cena", "Desayuno"),
    "grasas_azucares": ("Almuerzo", "Cena", "Desayuno"),
}

PRIORIDAD = {
    "lacteos_huevos": 0,
    "frutas": 2,
    "proteina_animal": 3,
    "legumbres": 4,
    "tuberculos": 5,
    "cereales": 5,
    "verduras": 6,
    "grasas_azucares": 7,
}

CEREALES_DESAYUNO = ("pan", "avena", "quinua", "kiwicha", "harina")

FAMILIAS_POR_GRUPO = {
    "Tuberculos y raices": "tuberculos",
    "Cereales y derivados": "cereales",
    "Legumbres": "legumbres",
    "Carnes y pescados": "proteina_animal",
    "Lacteos y huevos": "lacteos_huevos",
    "Frutas": "frutas",
    "Hortalizas": "verduras",
    "Azucares": "grasas_azucares",
    "Aceites y otros": "grasas_azucares",
}


def normalizar(texto) -> str:
    separado = unicodedata.normalize("NFKD", str(texto or ""))
    sin_tildes = "".join(c for c in separado if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def cargar_familias(ruta=None) -> dict:
    if ruta is None:
        ruta = (Path(__file__).resolve().parents[1] / "data"
                / "grupos_intercambio.json")
    ruta = Path(ruta)
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    familias = {}
    for ranura in datos.get("ranuras", []):
        for candidato in ranura.get("candidatos", []):
            familias[normalizar(candidato)] = ranura.get("ranura")
    catalogo = ruta.with_name("catalogo_nutricional.json")
    if catalogo.is_file():
        for alimento in json.loads(catalogo.read_text(
                encoding="utf-8")).get("alimentos", []):
            nombre = normalizar(alimento.get("nombre"))
            familia = FAMILIAS_POR_GRUPO.get(alimento.get("grupo"))
            if nombre and familia and nombre not in familias:
                familias[nombre] = familia
    return familias


def _preferencia(nombre: str, familia: str | None) -> tuple:
    texto = normalizar(nombre)
    if familia == "cereales" and any(
            termino in texto for termino in CEREALES_DESAYUNO):
        return ("Desayuno", "Almuerzo", "Cena")
    if familia == "grasas_azucares" and "azucar" in texto:
        return ("Desayuno", "Almuerzo", "Cena")
    return PREFERENCIAS.get(familia, ("Almuerzo", "Cena", "Desayuno"))


def _prioridad(nombre: str, familia: str | None) -> tuple:
    if familia == "cereales" and any(
            termino in normalizar(nombre) for termino in CEREALES_DESAYUNO):
        prioridad = 1
    elif familia == "grasas_azucares" and "azucar" in normalizar(nombre):
        prioridad = 1
    else:
        prioridad = PRIORIDAD.get(familia, 8)
    return prioridad, normalizar(nombre), nombre


def _familias_de(comida: dict, familias: dict) -> list:
    return [familias.get(normalizar(nombre))
            for nombre in comida["ingredientes"]]


def _puede_colocar(comida: dict, item: dict, familias: dict,
                   estricto: bool) -> bool:
    if len(comida["ingredientes"]) >= MAX_ALIMENTOS_COMIDA:
        return False
    if not estricto:
        return True
    presentes = _familias_de(comida, familias)
    familia = item["familia"]
    if familia in ALMIDONES and any(f in ALMIDONES for f in presentes):
        return False
    if familia in PROTEINAS and any(f in PROTEINAS for f in presentes):
        return False
    if familia == "frutas" and "frutas" in presentes:
        return False
    if familia == "grasas_azucares" and "grasas_azucares" in presentes:
        return False
    if familia == "verduras" and presentes.count("verduras") >= MAX_VERDURAS_COMIDA:
        return False
    return True


def repartir_comidas(canasta: dict, familias: dict | None = None) -> list:
    if familias is None:
        familias = cargar_familias()
    dias = max(1, int(canasta.get("dias") or 1))
    alimentos = []
    for indice, alimento in enumerate(canasta.get("alimentos", [])):
        if not isinstance(alimento, dict):
            continue
        nombre = alimento.get("nombre")
        if not isinstance(nombre, str) or not nombre:
            continue
        try:
            gramos = float(alimento.get("gramos") or 0.0)
        except (TypeError, ValueError):
            continue
        diarios = round(gramos / dias, 1)
        if diarios <= 0:
            continue
        alimentos.append({
            "nombre": nombre,
            "gramos": diarios,
            "familia": familias.get(normalizar(nombre)),
            "indice": indice,
        })
    comidas = {
        nombre: {"nombre": nombre, "ingredientes": {}}
        for nombre in COMIDAS
    }
    for item in sorted(alimentos, key=lambda a: _prioridad(
            a["nombre"], a["familia"])):
        destino = None
        for nombre_comida in _preferencia(item["nombre"], item["familia"]):
            if _puede_colocar(comidas[nombre_comida], item, familias, True):
                destino = nombre_comida
                break
        if destino is None:
            for nombre_comida in COMIDAS:
                if _puede_colocar(comidas[nombre_comida], item, familias, False):
                    destino = nombre_comida
                    break
        if destino is None:
            destino = min(
                COMIDAS,
                key=lambda c: (len(comidas[c]["ingredientes"]),
                               COMIDAS.index(c)))
        comidas[destino]["ingredientes"][item["nombre"]] = item["gramos"]
    return [comidas[nombre] for nombre in COMIDAS
            if comidas[nombre]["ingredientes"]]


def _pasos_deterministas(comida: dict, familias: dict) -> list:
    cocinar = []
    frescos = []
    acompanar = []
    for nombre in comida["ingredientes"]:
        familia = familias.get(normalizar(nombre))
        if familia in {"tuberculos", "cereales", "legumbres",
                       "proteina_animal"}:
            cocinar.append(nombre)
        elif familia in {"verduras", "frutas"}:
            frescos.append(nombre)
        else:
            acompanar.append(nombre)
    pasos = []
    if cocinar:
        pasos.append("Preparar " + ", ".join(cocinar) + ".")
    if frescos:
        pasos.append("Picar " + ", ".join(frescos) + ".")
    if acompanar:
        pasos.append("Servir con " + ", ".join(acompanar) + ".")
    return pasos or ["Servir."]


def menu_determinista(canasta: dict, reparto: list | None = None,
                      familias: dict | None = None) -> dict:
    if familias is None:
        familias = cargar_familias()
    if reparto is None:
        reparto = repartir_comidas(canasta, familias)
    comidas = [{
        "nombre": comida["nombre"],
        "ingredientes": dict(comida["ingredientes"]),
        "pasos": _pasos_deterministas(comida, familias),
    } for comida in reparto]
    dia = {"comidas": comidas}
    dias_plan = max(1, int(canasta.get("dias") or 7))
    return {"dias": [json.loads(json.dumps(dia))
                     for _ in range(dias_plan)]}
