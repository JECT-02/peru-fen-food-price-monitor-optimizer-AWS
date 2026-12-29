import json
import re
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


FRUTAS_FRASE = (
    "platano", "platano de isla", "manzana", "naranja", "mango", "papaya",
    "sandia", "melón", "melon", "pina", "mandarina", "guayaba",
)
TUBERCULOS_FRASE = ("papa", "camote", "yuca", "olluco", "arracacha")
LEGUMBRES_FRASE = (
    "frijol", "frejol", "lenteja", "garbanzo", "arveja", "haba", "tarhui",
)
CARNES_FRASE = ("pollo", "pavo", "res", "cerdo", "higado")
VERDURAS_HOJA = ("lechuga", "espinaca", "acelga", "col")
CONDIMENTOS_NOMBRE = ("cebolla de cabeza", "ajo", "aji fresco")


def es_preferencia_rapida(nota) -> bool:
    texto = normalizar(nota)
    if not texto:
        return False
    terminos = ("rapid", "express", "poco tiempo", "minutos",
                "sin cocinar", "muy simple", "lo mas simple", "sencill")
    return any(termino in texto for termino in terminos)


def _con_articulo(nombre: str) -> str:
    bajo = normalizar(nombre)
    palabras = bajo.split()
    if not palabras:
        return nombre
    base = _minuscula_inicial(nombre)
    if bajo.startswith("fideos") or (
            palabras[0].endswith("s") and palabras[0] not in ("res", "compas")):
        return "los " + base
    primera = palabras[0]
    femeninas = {"leche", "res", "coliflor", "sal"}
    if primera in femeninas or primera.endswith("a"):
        return "la " + base
    return "el " + base


def _minuscula_inicial(nombre: str) -> str:
    if not nombre:
        return nombre
    return nombre[0].lower() + nombre[1:]


def _tiene(bajo: str, termino: str) -> bool:
    return re.search(
        r"(?<![a-z0-9])" + re.escape(termino) + r"(?![a-z0-9])", bajo
    ) is not None


def _tiene_alguna(bajo: str, terminos) -> bool:
    return any(_tiene(bajo, termino) for termino in terminos)


def _regla_preparacion(nombre: str, familia: str | None) -> tuple:
    bajo = normalizar(nombre)
    articulo = _con_articulo(nombre)
    if "pechuga de pollo" in bajo:
        return (3, f"Cocinar {articulo} a la plancha con poco aceite "
                   "hasta que se cocine por completo.")
    if _tiene_alguna(bajo, CARNES_FRASE):
        return (3, f"Dorar {articulo} en una sarten con poco aceite "
                   "hasta que se cocine por completo.")
    if _tiene_alguna(bajo, ("pescado", "bonito")):
        return (3, f"Cocinar {articulo} a la plancha con poco aceite "
                   "hasta que se cocine por completo.")
    if _tiene_alguna(bajo, ("huevo", "huevos")):
        return (5, f"Sancochar {articulo} en agua por 8 minutos y pelar.")
    if _tiene(bajo, "leche"):
        return (6, f"Calentar {articulo} sin hervir.")
    if _tiene(bajo, "queso"):
        return (7, f"Desmenuzar {articulo} en trozos.")
    if _tiene(bajo, "cafe"):
        return (7, f"Colocar {articulo} en agua caliente y colar.")
    if _tiene(bajo, "pan"):
        return (5, f"Tostar {articulo} en una sarten o tostadora.")
    if _tiene(bajo, "arroz"):
        return (2, f"Cocer {articulo} en agua hasta que este al punto.")
    if _tiene(bajo, "fideos") or _tiene(bajo, "tallarin"):
        return (2, f"Hervir {articulo} en agua hasta que este al dente.")
    if _tiene(bajo, "harina"):
        return (2, f"Mezclar {articulo} con agua y cocinar en una sarten "
                   "hasta dorar.")
    if _tiene_alguna(bajo, ("quinua", "kiwicha")):
        return (2, f"Lavar y cocer {articulo} en agua hasta que este lista.")
    if _tiene(bajo, "avena"):
        return (2, f"Cocer {articulo} en agua hasta que espese.")
    if _tiene_alguna(bajo, TUBERCULOS_FRASE):
        return (1, f"Sancochar {articulo} en agua hasta que se ablande.")
    if _tiene_alguna(bajo, LEGUMBRES_FRASE):
        return (0, f"Cocer {articulo} en agua hasta que se ablande.")
    if _tiene(bajo, "platano"):
        return (6, f"Pelar y cortar {articulo} en rodajas.")
    if _tiene(bajo, "limon"):
        return (7, f"Exprimir {articulo} y reservar el jugo.")
    if _tiene(bajo, "palta"):
        return (6, f"Pelar y cortar {articulo} en laminas.")
    if _tiene(bajo, "naranja"):
        return (6, f"Pelar y cortar {articulo} en gajos.")
    if _tiene_alguna(bajo, FRUTAS_FRASE):
        return (6, f"Lavar y cortar {articulo} en porciones.")
    if _tiene_alguna(bajo, ("cebolla", "aji", "ajo", "apio")):
        return (6, f"Lavar y picar {articulo} finamente.")
    if _tiene_alguna(bajo, ("tomate", "pepino")):
        return (6, f"Lavar y picar {articulo} en cubos.")
    if _tiene(bajo, "zanahoria"):
        return (6, f"Lavar, pelar y rallar {articulo}.")
    if _tiene_alguna(bajo, VERDURAS_HOJA):
        return (6, f"Lavar y trozar {articulo}.")
    if _tiene_alguna(bajo, ("brocoli", "coliflor", "vainita")):
        return (6, f"Lavar y sancochar {articulo} en agua por 4 minutos.")
    if _tiene(bajo, "zapallo"):
        return (1, f"Pelar y sancochar {articulo} en cubos hasta que "
                   "se ablande.")
    if _tiene(bajo, "beterraga"):
        return (1, f"Lavar y sancochar {articulo}; pelar y cortar en cubos.")
    if _tiene(bajo, "choclo"):
        return (1, f"Sancochar {articulo} en agua hasta que se ablande.")
    if _tiene(bajo, "aceite"):
        return (8, f"Aliñar con {articulo}.")
    if _tiene(bajo, "azucar"):
        return (8, f"Endulzar al gusto con {articulo}.")
    if familia == "verduras":
        return (6, f"Lavar y picar {articulo}.")
    if familia == "frutas":
        return (6, f"Lavar y cortar {articulo} en porciones.")
    return (5, f"Cocinar {articulo} hasta que este listo.")


def _nombre_plato(comida: dict, familias: dict) -> str:
    prioridad = {"tuberculos": 0, "cereales": 0, "proteina_animal": 1,
                 "lacteos_huevos": 1, "legumbres": 1, "verduras": 2,
                 "frutas": 3}
    candidatos = []
    for indice, nombre in enumerate(comida["ingredientes"]):
        familia = familias.get(normalizar(nombre))
        if familia not in prioridad:
            continue
        if normalizar(nombre) in CONDIMENTOS_NOMBRE:
            continue
        candidatos.append((prioridad[familia], indice, nombre))
    if not candidatos:
        candidatos = [
            (4, indice, nombre)
            for indice, nombre in enumerate(comida["ingredientes"])
        ]
    candidatos.sort()
    elegidos = [
        _minuscula_inicial(nombre)
        for _, _, nombre in candidatos[:3]
    ]
    if not elegidos:
        return "Plato preparado"
    if len(elegidos) == 1:
        nombre_plato = elegidos[0]
    elif len(elegidos) == 2:
        nombre_plato = f"{elegidos[0]} con {elegidos[1]}"
    else:
        nombre_plato = f"{elegidos[0]} con {elegidos[1]} y {elegidos[2]}"
    return nombre_plato[0].upper() + nombre_plato[1:]


def _pasos_deterministas(comida: dict, familias: dict,
                         rapida: bool = False) -> list:
    acciones = []
    for indice, nombre in enumerate(comida["ingredientes"]):
        familia = familias.get(normalizar(nombre))
        orden, frase = _regla_preparacion(nombre, familia)
        acciones.append((orden, indice, frase))
    acciones.sort()
    frases = [frase for _, _, frase in acciones]
    if not frases:
        frases = ["Servir el plato."]
    limite = 3 if rapida else 4
    if len(frases) <= limite:
        pasos = frases
    else:
        pasos = frases[:limite - 1]
        pasos.append(" ".join(frases[limite - 1:]))
    pasos[0] = ("Pesar los ingredientes en crudo antes de cocinar. "
                + pasos[0])
    return pasos


def menu_determinista(canasta: dict, reparto: list | None = None,
                      familias: dict | None = None,
                      nota_redaccion: str = "") -> dict:
    if familias is None:
        familias = cargar_familias()
    if reparto is None:
        reparto = repartir_comidas(canasta, familias)
    rapida = es_preferencia_rapida(nota_redaccion)
    comidas = [{
        "nombre": _nombre_plato(comida, familias),
        "ingredientes": dict(comida["ingredientes"]),
        "pasos": _pasos_deterministas(comida, familias, rapida),
    } for comida in reparto]
    dia = {"comidas": comidas}
    dias_plan = max(1, int(canasta.get("dias") or 7))
    return {"dias": [json.loads(json.dumps(dia))
                     for _ in range(dias_plan)]}
