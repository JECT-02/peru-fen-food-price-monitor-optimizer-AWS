import json
import re
import unicodedata
from pathlib import Path

COMIDAS = ("Desayuno", "Almuerzo", "Cena")
MAX_ALIMENTOS_COMIDA = 5
MAX_VERDURAS_COMIDA = 2
MAX_PASOS_COMIDA = 4
MAX_PASOS_RAPIDA = 3
MAX_ACCION = 180

ALMIDONES = {"tuberculo", "cereal", "cereal_desayuno"}
PROTEINAS = {"proteina_animal", "legumbre", "lacteo"}
GRASAS_DULCES = {"azucar", "aceite", "grasa"}
VERDURAS_ROL = {"verdura", "palta"}
SALADOS_FRUTA = {
    "proteina_animal", "legumbre", "verdura", "tuberculo", "cereal",
    "palta", "aceite", "grasa",
}
SALADOS_AZUCAR = {
    "proteina_animal", "legumbre", "verdura", "tuberculo", "cereal",
    "palta", "aceite", "grasa",
}

ORDEN_ROLES = {
    "fruta": 0,
    "azucar": 1,
    "cafe": 2,
    "cereal_desayuno": 3,
    "lacteo": 4,
    "proteina_animal": 5,
    "legumbre": 6,
    "cereal": 7,
    "tuberculo": 8,
    "verdura": 9,
    "palta": 10,
    "aceite": 11,
    "grasa": 12,
    "otro": 13,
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

FEMENINAS = {
    "leche", "res", "coliflor", "sal", "palta", "papa", "sandia", "lenteja",
    "lentejas", "zanahoria", "lechuga", "cebolla", "avena", "quinua",
    "kiwicha", "harina", "naranja", "manzana", "mandarina", "papaya", "pina",
    "guayaba", "beterraga", "arveja", "arvejas", "haba", "habas", "vainita",
    "vainitas", "acelga", "col", "pechuga", "pechuga de pollo", "carne",
    "carne de res", "papa blanca", "papa amarilla", "papa huayro",
    "papa canchan", "leche evaporada", "leche en polvo", "leche fresca",
    "aceituna",
}
MASCULINOS = {
    "arroz", "arroz grano blanco", "pan", "pan frances", "pan de molde",
    "queso", "queso fresco", "pavo", "pollo", "pollo entero", "huevo",
    "huevos", "fideo", "fideos", "fideos tallarin", "frejol", "frejoles",
    "frijol", "frijoles", "garbanzo", "garbanzos", "tomate", "brocoli",
    "aceite", "aceite vegetal", "azucar", "azucar comercial",
    "azucar rubia", "cafe", "limon", "ajo", "apio", "choclo", "zapallo",
    "camote", "olluco", "tarhui", "melon", "mango", "platano", "pescado",
    "higado", "cerdo", "apio",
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


def _rol(nombre: str, familia: str | None) -> str:
    texto = normalizar(nombre)
    if "cafe" in texto:
        return "cafe"
    if "palta" in texto:
        return "palta"
    if familia == "grasas_azucares":
        if "azucar" in texto:
            return "azucar"
        if "aceite" in texto:
            return "aceite"
        return "grasa"
    if familia == "cereales":
        if any(termino in texto for termino in CEREALES_DESAYUNO):
            return "cereal_desayuno"
        return "cereal"
    if familia == "lacteos_huevos":
        return "lacteo"
    if familia == "frutas":
        return "fruta"
    if familia == "verduras":
        return "verdura"
    if familia == "tuberculos":
        return "tuberculo"
    if familia == "legumbres":
        return "legumbre"
    if familia == "proteina_animal":
        return "proteina_animal"
    return "otro"


def _puede_colocar(nombre_comida: str, item: dict, comidas: dict,
                   roles_por_comida: dict, estricto: bool) -> bool:
    if len(comidas[nombre_comida]["ingredientes"]) >= MAX_ALIMENTOS_COMIDA:
        return False
    if not estricto:
        return True
    roles = roles_por_comida[nombre_comida]
    rol = item["rol"]
    if rol in ALMIDONES and any(r in ALMIDONES for r in roles):
        return False
    if rol in PROTEINAS and any(r in PROTEINAS for r in roles):
        return False
    if rol == "fruta" and "fruta" in roles:
        return False
    if rol == "fruta" and any(r in SALADOS_FRUTA for r in roles):
        return False
    if rol in SALADOS_FRUTA and "fruta" in roles:
        return False
    if rol in GRASAS_DULCES and any(r in GRASAS_DULCES for r in roles):
        return False
    if rol == "azucar" and any(r in SALADOS_AZUCAR for r in roles):
        return False
    if rol in SALADOS_AZUCAR and "azucar" in roles:
        return False
    if rol == "cafe" and any(r in SALADOS_AZUCAR for r in roles):
        return False
    if rol in SALADOS_AZUCAR and "cafe" in roles:
        return False
    if rol == "palta" and ("fruta" in roles or "azucar" in roles):
        return False
    if rol in ("fruta", "azucar") and "palta" in roles:
        return False
    if rol == "lacteo" and "azucar" in roles:
        if "fruta" not in roles and "cereal_desayuno" not in roles:
            return False
    if rol == "azucar" and "lacteo" in roles:
        if "fruta" not in roles and "cereal_desayuno" not in roles:
            return False
    if (rol in VERDURAS_ROL
            and sum(1 for r in roles if r in VERDURAS_ROL)
            >= MAX_VERDURAS_COMIDA):
        return False
    return True


def _elegir_comida(item: dict, comidas: dict, roles_por_comida: dict) -> str:
    rol = item["rol"]
    if rol in ("fruta", "azucar", "cafe", "cereal_desayuno", "lacteo"):
        preferidas = ["Desayuno", "Almuerzo", "Cena"]
    else:
        preferidas = ["Almuerzo", "Cena", "Desayuno"]
    validas = [
        nombre_comida for nombre_comida in preferidas
        if _puede_colocar(nombre_comida, item, comidas,
                          roles_por_comida, True)
    ]
    if validas:
        if rol in ("fruta", "azucar", "cafe", "cereal_desayuno", "lacteo"):
            return validas[0]
        validas_comida = [
            nombre_comida for nombre_comida in validas
            if nombre_comida in ("Almuerzo", "Cena")
        ]
        if validas_comida:
            if rol in VERDURAS_ROL:
                return min(validas_comida, key=lambda c: (
                    sum(1 for r in roles_por_comida[c]
                        if r in VERDURAS_ROL),
                    len(comidas[c]["ingredientes"]),
                    -COMIDAS.index(c),
                ))
            return min(validas_comida, key=lambda c: (
                len(comidas[c]["ingredientes"]), COMIDAS.index(c)))
        return validas[0]
    for nombre_comida in preferidas:
        if _puede_colocar(nombre_comida, item, comidas,
                          roles_por_comida, False):
            return nombre_comida
    return min(
        COMIDAS,
        key=lambda c: (len(comidas[c]["ingredientes"]), COMIDAS.index(c)),
    )


def es_preferencia_proteina_carbohidrato(nota) -> bool:
    texto = normalizar(nota)
    if not texto:
        return False
    terminos = (
        "proteinas con carbohidratos", "proteina con carbohidratos",
        "proteinas con carbos", "proteina con carbos",
        "carbohidratos saciantes", "carbohidrato saciante",
        "carbos saciantes", "carbohidratos rapidos", "carbos rapidos",
        "acompanamiento saciante", "acompanamientos saciantes",
        "acompanamiento llenador", "acompanamientos llenadores",
    )
    return any(termino in texto for termino in terminos)


def es_preferencia_mismo_desayuno_almuerzo(nota) -> bool:
    texto = normalizar(nota)
    if not texto:
        return False
    ambos = ("desayuno" in texto and "almuerzo" in texto)
    if ambos and any(
            termino in texto for termino in (
                "mismo plato", "misma preparacion", "lo mismo", "igual",
                "repetir", "repite", "una sola", "una vez", "compartir",
                "compartido", "compartida",
            )):
        return True
    return any(termino in texto for termino in (
        "una sola coccion", "una sola preparacion", "cocinar una vez",
        "cocino una vez", "preparar una vez", "preparo una vez",
        "comida para llevar", "meal prep",
    ))


def _repartir_mismo_desayuno_almuerzo(items: list) -> list | None:
    por_rol = {}
    for item in items:
        por_rol.setdefault(item["rol"], []).append(item)

    def primero(roles):
        for rol in roles:
            candidatos = por_rol.get(rol, [])
            if candidatos:
                return candidatos[0]
        return None

    proteina = primero(("proteina_animal", "legumbre", "lacteo"))
    almidon = primero(("tuberculo", "cereal", "cereal_desayuno"))
    seleccionados = []
    if proteina:
        seleccionados.append(proteina)
    if almidon:
        seleccionados.append(almidon)
    verduras = por_rol.get("verdura", []) + por_rol.get("palta", [])
    for verdura in verduras[:MAX_VERDURAS_COMIDA]:
        if len(seleccionados) >= MAX_ALIMENTOS_COMIDA:
            break
        seleccionados.append(verdura)
    if not seleccionados:
        return None
    for item in seleccionados:
        if item["gramos"] < 0.2:
            return None
    nombres = [item["nombre"] for item in seleccionados]
    desayuno = {}
    almuerzo = {}
    for item in seleccionados:
        primera = round(item["gramos"] / 2.0, 1)
        segunda = round(item["gramos"] - primera, 1)
        if primera <= 0 or segunda <= 0:
            return None
        desayuno[item["nombre"]] = primera
        almuerzo[item["nombre"]] = segunda
    seleccionado_set = set(nombres)
    cena = {
        item["nombre"]: item["gramos"]
        for item in items
        if item["nombre"] not in seleccionado_set
    }
    resultado = [
        {"nombre": "Desayuno", "ingredientes": desayuno},
        {"nombre": "Almuerzo", "ingredientes": almuerzo},
    ]
    if cena:
        resultado.append({"nombre": "Cena", "ingredientes": cena})
    return resultado


def _evita_lacteo_fruta(nota) -> bool:
    texto = normalizar(nota)
    if not texto:
        return False
    rechazos = (
        "queso con sandia", "sandia con queso", "queso con fruta",
        "fruta con queso", "lacteo con fruta", "fruta con lacteo",
    )
    return any(rechazo in texto for rechazo in rechazos)


def _repartir_proteina_carbohidrato(items: list) -> list | None:
    comidas = {
        nombre: {"nombre": nombre, "ingredientes": {}}
        for nombre in COMIDAS
    }
    roles_por_comida = {nombre: [] for nombre in COMIDAS}

    def por_rol(rol):
        return [item for item in items if item["rol"] == rol]

    def tiene(meal, rol):
        return rol in roles_por_comida[meal]

    def capacidad(meal):
        return len(comidas[meal]["ingredientes"]) < MAX_ALIMENTOS_COMIDA

    def cabe(meal, item):
        if not capacidad(meal):
            return False
        rol = item["rol"]
        roles = roles_por_comida[meal]
        if rol in ALMIDONES and any(r in ALMIDONES for r in roles):
            return False
        if rol in PROTEINAS and any(r in PROTEINAS for r in roles):
            return False
        if (rol in VERDURAS_ROL
                and sum(1 for r in roles if r in VERDURAS_ROL)
                >= MAX_VERDURAS_COMIDA):
            return False
        if rol == "lacteo" and "fruta" in roles:
            return False
        if rol == "fruta" and ("lacteo" in roles or "legumbre" in roles):
            return False
        if rol == "legumbre" and "fruta" in roles:
            return False
        if (rol == "azucar" and any(r in SALADOS_AZUCAR for r in roles)
                and "fruta" not in roles):
            return False
        if (rol in SALADOS_AZUCAR and "azucar" in roles
                and "fruta" not in roles):
            return False
        return True

    def colocar(item, destinos):
        for meal in destinos:
            if cabe(meal, item):
                comidas[meal]["ingredientes"][item["nombre"]] = item["gramos"]
                roles_por_comida[meal].append(item["rol"])
                return True
        return False

    restantes = list(items)
    colocados = []

    def tomar(predicado):
        elegidos = [item for item in restantes if predicado(item)]
        for item in elegidos:
            restantes.remove(item)
        return elegidos

    for item in tomar(lambda i: i["rol"] in ("cafe", "cereal_desayuno")):
        if not colocar(item, ["Desayuno"]):
            return None
        colocados.append(item)
    for item in tomar(lambda i: i["rol"] == "lacteo"):
        if not colocar(item, ["Desayuno", "Almuerzo", "Cena"]):
            return None
        colocados.append(item)
    if tiene("Desayuno", "lacteo") or tiene("Desayuno",
                                            "cereal_desayuno"):
        if not any(r in ALMIDONES for r in roles_por_comida["Desayuno"]):
            for item in tomar(lambda i: i["rol"] == "tuberculo"):
                if colocar(item, ["Desayuno"]):
                    colocados.append(item)
                else:
                    restantes.append(item)
                break
    for item in tomar(lambda i: i["rol"] == "proteina_animal"):
        if not colocar(item, ["Almuerzo", "Cena"]):
            return None
        colocados.append(item)
    for item in tomar(lambda i: i["rol"] == "legumbre"):
        destinos = ["Cena", "Almuerzo"]
        if tiene("Almuerzo", "proteina_animal"):
            destinos = ["Cena", "Almuerzo"]
        elif tiene("Cena", "proteina_animal"):
            destinos = ["Almuerzo", "Cena"]
        if not colocar(item, destinos):
            return None
        colocados.append(item)
    for item in tomar(lambda i: i["rol"] in ("cereal", "tuberculo")):
        destinos = []
        if tiene("Almuerzo", "proteina_animal"):
            destinos.append("Almuerzo")
        if tiene("Cena", "legumbre") or tiene("Cena", "proteina_animal"):
            destinos.append("Cena")
        destinos.extend(["Almuerzo", "Cena", "Desayuno"])
        if not colocar(item, destinos):
            return None
        colocados.append(item)
    frutas = tomar(lambda i: i["rol"] == "fruta")
    for item in frutas:
        destinos = []
        if tiene("Almuerzo", "proteina_animal"):
            destinos.append("Almuerzo")
        if tiene("Cena", "proteina_animal"):
            destinos.append("Cena")
        destinos.extend([
            meal for meal in ("Almuerzo", "Cena", "Desayuno")
            if not tiene(meal, "lacteo") and not tiene(meal, "legumbre")
        ])
        if not colocar(item, destinos):
            return None
        colocados.append(item)
    for item in tomar(lambda i: i["rol"] == "azucar"):
        destinos = [
            meal for meal in ("Almuerzo", "Cena", "Desayuno")
            if tiene(meal, "fruta")
        ]
        destinos.extend(["Desayuno", "Almuerzo", "Cena"])
        if not colocar(item, destinos):
            return None
        colocados.append(item)
    for item in tomar(lambda i: i["rol"] in VERDURAS_ROL):
        destinos = ["Almuerzo", "Cena", "Desayuno"]
        if not colocar(item, destinos):
            return None
        colocados.append(item)
    for item in tomar(lambda i: i["rol"] in ("aceite", "grasa")):
        destinos = ["Almuerzo", "Cena", "Desayuno"]
        if not colocar(item, destinos):
            return None
        colocados.append(item)
    for item in list(restantes):
        destinos = ["Almuerzo", "Cena", "Desayuno"]
        if not colocar(item, destinos):
            return None
        restantes.remove(item)
        colocados.append(item)
    if len(colocados) != len(items):
        return None
    return [comidas[nombre] for nombre in COMIDAS
            if comidas[nombre]["ingredientes"]]


def repartir_comidas(canasta: dict, familias: dict | None = None,
                     nota_redaccion: str = "") -> list:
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
        familia = familias.get(normalizar(nombre))
        alimentos.append({
            "nombre": nombre,
            "gramos": diarios,
            "familia": familia,
            "rol": _rol(nombre, familia),
            "indice": indice,
        })
    alimentos.sort(key=lambda item: (
        ORDEN_ROLES.get(item["rol"], 99), item["indice"]))
    base = None
    if (es_preferencia_proteina_carbohidrato(nota_redaccion)
            or _evita_lacteo_fruta(nota_redaccion)):
        base = _repartir_proteina_carbohidrato(alimentos)
    if base is None:
        comidas = {
            nombre: {"nombre": nombre, "ingredientes": {}}
            for nombre in COMIDAS
        }
        roles_por_comida = {nombre: [] for nombre in COMIDAS}
        for item in alimentos:
            destino = _elegir_comida(item, comidas, roles_por_comida)
            comidas[destino]["ingredientes"][item["nombre"]] = item["gramos"]
            roles_por_comida[destino].append(item["rol"])
        base = [comidas[nombre] for nombre in COMIDAS
                if comidas[nombre]["ingredientes"]]
    if es_preferencia_mismo_desayuno_almuerzo(nota_redaccion):
        compartido = _repartir_mismo_desayuno_almuerzo(alimentos)
        if compartido is not None:
            return compartido
    return base


FRUTAS_FRASE = (
    "platano", "platano de isla", "manzana", "naranja", "mango", "papaya",
    "sandia", "melon", "pina", "mandarina", "guayaba",
)
TUBERCULOS_FRASE = ("papa", "camote", "yuca", "olluco", "arracacha")
LEGUMBRES_FRASE = (
    "frijol", "frejol", "lenteja", "garbanzo", "arveja", "haba", "tarhui",
)
CARNES_FRASE = ("pollo", "pavo", "res", "cerdo", "higado")
VERDURAS_CRUDAS = ("lechuga", "tomate", "pepino", "palta", "apio")
VERDURAS_COCIDAS = (
    "zanahoria", "brocoli", "coliflor", "vainita", "zapallo", "beterraga",
    "choclo", "col", "acelga", "espinaca",
)
AROMATICOS = ("cebolla", "ajo", "aji")


def es_preferencia_rapida(nota) -> bool:
    texto = normalizar(nota)
    if not texto:
        return False
    terminos = (
        "rapid", "express", "poco tiempo", "minutos", "sin cocinar",
        "muy simple", "lo mas simple", "sencill", "breve", "facil",
        "practic", "sin complic",
    )
    return any(termino in texto for termino in terminos)


def es_preferencia_ligera(nota) -> bool:
    texto = normalizar(nota)
    if not texto:
        return False
    terminos = (
        "carbohidrato ligero", "carbohidratos ligeros", "carbos ligeros",
        "poco contenido calorico", "bajo aporte calorico",
        "bajo contenido calorico", "acompanamiento ligero",
        "acompanamientos ligeros", "comida ligera", "comidas ligeras",
        "plato ligero", "platos ligeros", "opcion ligera",
        "opciones ligeras",
    )
    return any(termino in texto for termino in terminos)


def _minuscula_inicial(nombre: str) -> str:
    if not nombre:
        return nombre
    return nombre[0].lower() + nombre[1:]


def _capitalizar(nombre: str) -> str:
    if not nombre:
        return nombre
    return nombre[0].upper() + nombre[1:]


def _tiene(bajo: str, termino: str) -> bool:
    return re.search(
        r"(?<![a-z0-9])" + re.escape(termino) + r"(?![a-z0-9])", bajo
    ) is not None


def _tiene_alguna(bajo: str, terminos) -> bool:
    return any(_tiene(bajo, termino) for termino in terminos)


def _con_articulo(nombre: str) -> str:
    bajo = normalizar(nombre)
    palabras = bajo.split()
    if not palabras:
        return nombre
    base = _minuscula_inicial(nombre)
    primera = palabras[0]
    if primera.endswith("s") and primera not in ("res",):
        if primera in (
                "fideos", "huevos", "frejoles", "frijoles", "garbanzos",
                "franceses"):
            return "los " + base
        if primera.endswith(("as", "es")):
            return "las " + base
        return "los " + base
    if bajo in FEMENINAS:
        return "la " + base
    if bajo in MASCULINOS:
        return "el " + base
    if (primera.endswith("a") or primera.endswith("ion")
            or primera.endswith("dad") or primera.endswith("tud")):
        return "la " + base
    return "el " + base


def _enumera(nombres: list) -> str:
    partes = [_con_articulo(nombre) for nombre in nombres]
    if not partes:
        return ""
    if len(partes) == 1:
        return partes[0]
    return ", ".join(partes[:-1]) + " y " + partes[-1]


def _plural_legumbre(nombre: str) -> str:
    bajo = normalizar(nombre)
    if "frejol" in bajo or "frijol" in bajo:
        return "Frejoles"
    if "lenteja" in bajo:
        return "Lentejas"
    if "garbanzo" in bajo:
        return "Garbanzos"
    if "arveja" in bajo:
        return "Arvejas"
    if "haba" in bajo:
        return "Habas"
    if "tarhui" in bajo:
        return "Tarhui"
    return nombre


def _por_rol(comida: dict, roles: dict | None = None) -> dict:
    agrupados = {}
    for nombre in comida.get("ingredientes", {}):
        rol = (roles or {}).get(nombre)
        if rol is None:
            rol = _rol(nombre, None)
        agrupados.setdefault(rol, []).append(nombre)
    return agrupados


def _con_ensalada(base: str, verduras: list, tiene_almidon: bool) -> str:
    if not verduras:
        return base
    if tiene_almidon and len(verduras) >= 2:
        return base + " y ensalada"
    return base + (" y " if tiene_almidon else " con ") + _minuscula_inicial(
        verduras[0])


def _nombre_plato(comida: dict, roles: dict | None = None,
                  ligera: bool = False) -> str:
    grupos = _por_rol(comida, roles)
    frutas = grupos.get("fruta", [])
    cereales_desayuno = grupos.get("cereal_desayuno", [])
    lacteos = grupos.get("lacteo", [])
    azucares = grupos.get("azucar", [])
    legumbres = grupos.get("legumbre", [])
    proteinas = grupos.get("proteina_animal", [])
    cereales = grupos.get("cereal", [])
    tuberculos = grupos.get("tuberculo", [])
    verduras = grupos.get("verdura", []) + grupos.get("palta", [])

    def completo(base: str) -> str:
        if frutas:
            fruta = _minuscula_inicial(frutas[0])
            if azucares:
                azucar = ("azucar" if "azucar" in normalizar(azucares[0])
                          else _minuscula_inicial(azucares[0]))
                return _capitalizar(
                    f"{base}, {fruta} con {azucar} de postre")
            return _capitalizar(f"{base}, {fruta} de postre")
        return _capitalizar(base)

    if frutas and not legumbres and not proteinas:
        fruta = _minuscula_inicial(frutas[0])
        if cereales_desayuno:
            cereal = _minuscula_inicial(cereales_desayuno[0])
            base = cereal
            if lacteos:
                base = f"{cereal} con {_minuscula_inicial(lacteos[0])}"
            if verduras:
                base += f" y {_minuscula_inicial(verduras[0])}"
            if azucares or verduras:
                return completo(base)
            if lacteos:
                return _capitalizar(f"{base} y {fruta}")
            return _capitalizar(f"{base} con {fruta}")
        if lacteos:
            base = f"{fruta} con {_minuscula_inicial(lacteos[0])}"
            if verduras:
                base += f" y {_minuscula_inicial(verduras[0])}"
            return _capitalizar(base)
        if azucares:
            return _capitalizar(
                f"{fruta} con {_minuscula_inicial(azucares[0])}")
        return _capitalizar(f"{fruta} picada")
    if legumbres:
        legumbre = _minuscula_inicial(_plural_legumbre(legumbres[0]))
        if ligera and verduras:
            if tuberculos:
                return _capitalizar(
                    f"{legumbre} con {_minuscula_inicial(tuberculos[0])} y "
                    "ensalada")
            if cereales:
                return _capitalizar(
                    f"{legumbre} con {_minuscula_inicial(cereales[0])} y "
                    "ensalada")
            nombres_verdura = " y ".join(
                _minuscula_inicial(nombre) for nombre in verduras[:2])
            return _capitalizar(f"{legumbre} con {nombres_verdura}")
        if tuberculos:
            base = f"Guiso de {legumbre} con {_minuscula_inicial(tuberculos[0])}"
            base = _con_ensalada(base, verduras, True)
        elif cereales:
            cereal = normalizar(cereales[0])
            if "arroz" in cereal:
                base = f"{_capitalizar(legumbre)} con arroz"
            else:
                base = (f"{_capitalizar(legumbre)} con "
                        f"{_minuscula_inicial(cereales[0])}")
            base = _con_ensalada(base, verduras, True)
        else:
            base = f"Guiso de {legumbre}"
            if verduras:
                nombres_verdura = " y ".join(
                    _minuscula_inicial(nombre) for nombre in verduras[:2])
                base += f" con {nombres_verdura}"
        return _capitalizar(base)
    if proteinas:
        proteina = _minuscula_inicial(proteinas[0])
        if ligera and verduras:
            if cereales:
                return completo(
                    f"{proteina} con {_minuscula_inicial(cereales[0])} y "
                    "ensalada")
            if tuberculos:
                return completo(
                    f"{proteina} con {_minuscula_inicial(tuberculos[0])} y "
                    "ensalada")
            return completo(
                f"{proteina} con ensalada de "
                f"{_minuscula_inicial(verduras[0])}")
        if cereales:
            cereal = normalizar(cereales[0])
            if "arroz" in cereal:
                base = f"Arroz con {proteina}"
            elif "fideo" in cereal or "tallarin" in cereal:
                base = f"Tallarines con {proteina}"
            else:
                base = (f"{_capitalizar(proteina)} con "
                        f"{_minuscula_inicial(cereales[0])}")
            base = _con_ensalada(base, verduras, True)
        elif tuberculos:
            base = (f"{_capitalizar(proteina)} con "
                    f"{_minuscula_inicial(tuberculos[0])}")
            base = _con_ensalada(base, verduras, True)
        else:
            base = _capitalizar(proteina)
            if verduras:
                base += f" con {_minuscula_inicial(verduras[0])}"
        return completo(base)
    if lacteos:
        lacteo = _minuscula_inicial(lacteos[0])
        if cereales_desayuno:
            base = (f"{_minuscula_inicial(cereales_desayuno[0])} con "
                    f"{lacteo}")
            base = _con_ensalada(base, verduras, True)
        elif cereales:
            base = (f"{_capitalizar(_minuscula_inicial(cereales[0]))} con "
                    f"{lacteo}")
            base = _con_ensalada(base, verduras, True)
        elif tuberculos:
            base = (f"{_capitalizar(_minuscula_inicial(tuberculos[0]))} con "
                    f"{lacteo}")
            base = _con_ensalada(base, verduras, True)
        else:
            base = _capitalizar(lacteo)
            if verduras:
                base += f" con {_minuscula_inicial(verduras[0])}"
        return completo(base)
    if cereales or tuberculos:
        almidon = (cereales or tuberculos)[0]
        base = _capitalizar(_minuscula_inicial(almidon))
        return _con_ensalada(base, verduras, False)
    if verduras:
        if len(verduras) >= 2:
            return _capitalizar(
                f"Ensalada de {_minuscula_inicial(verduras[0])} y "
                f"{_minuscula_inicial(verduras[1])}")
        return _capitalizar(f"{verduras[0]} preparado")
    nombres = list(comida.get("ingredientes", {}))
    if not nombres:
        return "Plato preparado"
    return _capitalizar(" con ".join(_minuscula_inicial(n) for n in nombres[:3]))


def _acciones_preparacion(comida: dict, roles: dict | None = None) -> list:
    grupos = _por_rol(comida, roles)
    frutas = grupos.get("fruta", [])
    azucares = grupos.get("azucar", [])
    es_postre = bool(frutas) and (
        bool(grupos.get("proteina_animal"))
        or bool(grupos.get("legumbre")))
    acciones = []
    for nombre in grupos.get("legumbre", []):
        acciones.append(
            f"Cocer {_con_articulo(nombre)} en agua hasta que este tierna.")
    for nombre in grupos.get("tuberculo", []):
        acciones.append(
            f"Sancochar {_con_articulo(nombre)} en agua hasta que se ablande.")
    for nombre in grupos.get("cereal", []):
        bajo = normalizar(nombre)
        if "fideo" in bajo or "tallarin" in bajo:
            acciones.append(
                f"Hervir {_con_articulo(nombre)} en agua hasta que este "
                "al dente.")
        elif "arroz" in bajo:
            acciones.append(
                f"Cocer {_con_articulo(nombre)} en agua hasta que este al "
                "punto.")
        else:
            acciones.append(
                f"Cocer {_con_articulo(nombre)} en agua hasta que este listo.")
    for nombre in grupos.get("cereal_desayuno", []):
        bajo = normalizar(nombre)
        if "pan" in bajo:
            acciones.append(f"Tostar {_con_articulo(nombre)}.")
        elif "avena" in bajo:
            acciones.append(
                f"Cocer {_con_articulo(nombre)} en agua hasta que espese.")
        elif "harina" in bajo:
            acciones.append(
                f"Mezclar {_con_articulo(nombre)} con agua y cocinar en una "
                "sarten hasta dorar.")
        else:
            acciones.append(
                f"Lavar y cocer {_con_articulo(nombre)} en agua hasta que "
                "este lista.")
    for nombre in grupos.get("proteina_animal", []):
        bajo = normalizar(nombre)
        if "pechuga" in bajo or "pescado" in bajo or "bonito" in bajo:
            acciones.append(
                f"Cocinar {_con_articulo(nombre)} a la plancha con poco aceite "
                "hasta que este cocido.")
        else:
            acciones.append(
                f"Dorar {_con_articulo(nombre)} en una sarten con poco aceite "
                "hasta que este cocido.")
    for nombre in grupos.get("lacteo", []):
        bajo = normalizar(nombre)
        if "huevo" in bajo:
            acciones.append(
                f"Sancochar {_con_articulo(nombre)} en agua por 8 minutos y "
                "pelar.")
        elif "queso" in bajo:
            acciones.append(f"Desmenuzar {_con_articulo(nombre)} en trozos.")
        elif "leche en polvo" in bajo:
            acciones.append(
                f"Disolver {_con_articulo(nombre)} en agua tibia.")
        elif "leche" in bajo:
            acciones.append(f"Calentar {_con_articulo(nombre)} sin hervir.")
        else:
            acciones.append(f"Cocinar {_con_articulo(nombre)} hasta que este "
                            "listo.")
    if es_postre:
        if frutas:
            if len(frutas) == 1:
                accion = f"Lavar y cortar {_con_articulo(frutas[0])} en cubos"
            else:
                accion = f"Lavar y cortar {_enumera(frutas)} en cubos"
            if azucares:
                accion += f" y agregar {_enumera(azucares)} al gusto"
            acciones.append(accion + " para el postre.")
    else:
        for nombre in frutas:
            bajo = normalizar(nombre)
            if "platano" in bajo:
                acciones.append(f"Pelar y cortar {_con_articulo(nombre)} en "
                                "rodajas.")
            else:
                acciones.append(
                    f"Lavar y cortar {_con_articulo(nombre)} en cubos.")
    verduras = grupos.get("verdura", []) + grupos.get("palta", [])
    crudas = []
    cocidas = []
    aromaticas = []
    otras = []
    for nombre in verduras:
        bajo = normalizar(nombre)
        if "palta" in bajo:
            crudas.append(nombre)
        elif _tiene_alguna(bajo, AROMATICOS):
            aromaticas.append(nombre)
        elif _tiene_alguna(bajo, VERDURAS_CRUDAS):
            crudas.append(nombre)
        elif _tiene_alguna(bajo, VERDURAS_COCIDAS):
            cocidas.append(nombre)
        else:
            otras.append(nombre)
    if crudas:
        acciones.append(f"Lavar y cortar {_enumera(crudas)}.")
    if cocidas:
        acciones.append(
            f"Sancochar {_enumera(cocidas)} en agua por 5 minutos.")
    if aromaticas:
        acciones.append(f"Picar {_enumera(aromaticas)} finamente.")
    if otras:
        acciones.append(f"Lavar y picar {_enumera(otras)}.")
    if not es_postre:
        for nombre in azucares:
            acciones.append(f"Agregar {_con_articulo(nombre)} al gusto.")
    for nombre in grupos.get("cafe", []):
        acciones.append(f"Preparar {_con_articulo(nombre)} en agua caliente y "
                        "colar.")
    aceites = grupos.get("aceite", [])
    if aceites and not any(
            grupos.get(rol) for rol in (
                "legumbre", "tuberculo", "cereal", "proteina_animal")):
        acciones.append(f"Aliñar con {_con_articulo(aceites[0])} en poca "
                        "cantidad.")
    if not acciones:
        acciones.append("Cocinar los ingredientes hasta que esten listos.")
    return acciones


def _recortar(texto: str, limite: int) -> str:
    if len(texto) <= limite:
        return texto
    corte = texto[:limite].rsplit(" ", 1)[0].rstrip(" ,;.")
    return corte or texto[:limite]


def _limitar_pasos(acciones: list, max_pasos: int) -> list:
    pasos = [accion.strip() for accion in acciones if accion.strip()]
    if not pasos:
        pasos = ["Servir el plato."]
    while len(pasos) > max_pasos:
        unida = _recortar(pasos[-2] + " " + pasos[-1], MAX_ACCION)
        pasos[-2:] = [unida]
    return pasos


def _pasos_deterministas(comida: dict, roles: dict | None = None,
                         rapida: bool = False) -> list:
    acciones = _acciones_preparacion(comida, roles)
    max_pasos = MAX_PASOS_RAPIDA if rapida else MAX_PASOS_COMIDA
    pasos = _limitar_pasos(acciones, max_pasos)
    prefijo = "Pesar los ingredientes en crudo antes de cocinar. "
    pasos[0] = _recortar(prefijo + pasos[0], 235)
    if not pasos[0].startswith("Pesar los ingredientes en crudo"):
        pasos[0] = prefijo + pasos[0]
    return pasos


def menu_determinista(canasta: dict, reparto: list | None = None,
                      familias: dict | None = None,
                      nota_redaccion: str = "") -> dict:
    if familias is None:
        familias = cargar_familias()
    if reparto is None:
        reparto = repartir_comidas(canasta, familias, nota_redaccion)
    rapida = es_preferencia_rapida(nota_redaccion)
    ligera = (
        es_preferencia_ligera(nota_redaccion)
        or es_preferencia_proteina_carbohidrato(nota_redaccion)
        or _evita_lacteo_fruta(nota_redaccion)
    )
    comidas = []
    for comida in reparto:
        roles = {
            nombre: _rol(nombre, familias.get(normalizar(nombre)))
            for nombre in comida["ingredientes"]
        }
        comidas.append({
            "nombre": _nombre_plato(comida, roles, ligera),
            "ingredientes": dict(comida["ingredientes"]),
            "pasos": _pasos_deterministas(comida, roles, rapida),
        })
    dia = {"comidas": comidas}
    dias_plan = max(1, int(canasta.get("dias") or 7))
    return {"dias": [json.loads(json.dumps(dia))
                     for _ in range(dias_plan)]}
