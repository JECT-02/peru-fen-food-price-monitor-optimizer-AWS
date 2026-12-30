import difflib
import re
import unicodedata

from src.catalogo import FALLBACKS, PRODUCTO_CLASE, TERMINOS

UMBRAL_FUZZY = 0.82

EXCLUIDOS = (
    "atun", "jugo", "yogurt", "mermelada", "galleta",
    "crema de leche", "cebolla china", "zapallo italiano", "zapallo loche",
    "papa color", "papa huamantanga", "papa negra andina",
    "papa peruanita", "papa unica", "papa yungay",
    "sin azucar", "sin azucares", "cero azucar", "zero azucar",
    "vinagre", "salsa", "sopa", "instantane", "ramen", "ramyun",
    "chapagetti", "ensalada", "hummus", "crema de", "pure de",
    "germinado", "pitacrisps", "puffs", "snack", "chocolate",
    "caramelo", "golosina", "bombon", "wafer", "oblea", "alfajor",
    "hornead", "gragea", "spray", "aerosol", "corporal", "sabor",
    "macerad", "rellen", "enrollad", "prefrit", "fortificante",
    "punchao", "conserva", "enlatad", "refrit", "tocino", "jalapeno",
    "mantequilla", "mixtura", "deshidratad", "parafinad", "cereal de",
    "con cacao", "con maca", "con chocolate", "con canela",
    "pack quaker", "agua de", "nectar de", "bebida de", "bebida",
    "gaseosa", "codorniz", "pepinillo", "cherry", "nectar", "vaso",
    "pastel", "piqueo", "turron", "crunch", "chocopop", "granola",
    "chips", "pasta de", "stevia", "liofilizad", "salmuera", "salad",
    "frito", "frita", "ahumad", "vegano", "claras de huevo", "frozen",
    "barra", "preparad", "aderezad", "lista para comer", "milanesa",
    "dedito", "empanizad", "brownie", "torta", "queque", "mezcla",
    "palito",
)

EXCLUSIONES_FRESCOS = (
    "pulpa", "concentrado", "jugo", "mix", "bandeja", "deshidratad",
    "congelad", "precocid", "en trozos", "baby", "bebe", "baston",
    "cubos", "rodajas", "desgranad", "desvainad", "partida", "picad",
    "molido", "oregano",
)

EXCLUSIONES_POR_CANONICO = {
    "Aceite vegetal": (
        "oliva", "girasol", "maiz", "palta", "coco", "ajonjoli",
        "sesamo", "cartamo", "arroz", "mezcla", "para freir",
        "en aceite", "lata", "sardina", "anchoa", "filete",
        "ajo picado", "canola", "c?rtamo",
    ),
    "Aceite de girasol": ("mezcla", "oliva", "palta", "coco"),
    "Aceite de maiz": ("mezcla", "oliva", "palta", "coco"),
    "Arroz grano blanco": ("con leche", "inflado", "tostado", "snack",
                           "harina", "pastel", "pokki", "tortita",
                           "penne", "spaghetti", "cereal", "pasta",
                           "papel", "fideos", "mix"),
    "Avena": ("maca", "canela", "berries", "vainilla", "proteina",
              "mix", "sabor", "harina", "fitness", "salvado"),
    "Azucar comercial": ("impalpable", "sirope", "ketchup", "stevia",
                         "de coco", "light", "onza"),
    "Azucar rubia": ("impalpable", "sirope", "ketchup", "stevia",
                     "de coco", "light", "onza"),
    "Cafe": ("instantane", "liofilizad", "soluble", "frasco"),
    "Quinua": ("avena", "maca", "cacao", "mix", "hojuelas", "precocid",
               "penne", "pasta", "spaghetti", "fideos", "harina", "chips",
               "barra", "cereal", "galleta", "granola", "turron"),
    "Fideos tallarin": ("salsa", "vaso", "bowl", "sabor", "arroz",
                        "quinua", "lenteja", "garbanzo", "maiz",
                        "integral?", "pappardelle"),
    "Harina de trigo": (
        "maiz", "soya", "maca", "avena", "semilla", "linaza", "salvado",
        "arroz", "yuca", "coco", "lucuma", "canihua", "quinua",
        "preparada", "alfajor", "proteina", "mix", "almendra", "nuez",
        "mani", "pistacho", "avellana", "garbanzo", "lenteja", "arveja",
        "haba", "tarhui", "palito", "brownie", "caramel", "duncan",
        "torta", "queque", "mezcla",
    ),
    "Arveja grano verde": ("picante", "partida", "desvainad"),
    "Ajo": ("picad", "molido", "pelad"),
    "Garbanzo": ("cocid", "picante", "frito", "salado", "lata"),
    "Haba grano verde": ("polvo", "piqueo", "salado", "saladas",
                         "bandeja", "tostad"),
    "Kiwicha": ("avena", "mix", "hojuelas", "precocid", "cereal",
                "turron", "granola", "barra", "galleta"),
    "Leche evaporada": ("condensada",),
    "Leche fresca": ("chocolate",),
    "Lenteja": ("spaghetti", "pasta", "fideo", "harina", "chocopop",
                "preparad", "aderezad", "lista para comer"),
    "Limon": ("dulce",),
    "Pan frances": ("pan pita", "pan fuente", "pan de molde",
                    "oregano", "mini francesitos", "precocid",
                    "congelad", "refrigerad"),
    "Pan de molde": ("camote", "brioche", "multisemillas", "multigran",
                     "miel", "hierbas", "yema"),
    "Pollo entero": (
        "pechuga", "pierna", "muslo", "alita", "alas", "pescuezo",
        "filete", "higado", "corazon", "molleja", "molida", "jamon",
        "jamonada", "chicharron", "apanad", "nugget", "salchicha",
        "chorizo", "pavo", "pavita", "corte", "presas", "pata", "sasami",
        "suprema", "rollito", "strip", "milanesa", "dedito", "empanizad",
        "empanada", "hamburguesa", "muslito", "drumett", "piernita",
        "pollada", "brasa", "asado", "rostizad", "broaster", "hornead", "horno",
        "plancha", "parrilla", "parrillero", "caldo", "sopa",
        "sazonador", "sazonad", "marinad", "macerad", "aderezad", "sabor",
        "preparad", "elaborad", "trozad", "piezas", "cuartos",
        "alimento para", "comida para", "gato", "perro", "mascota",
        "galleta", "disfraz", "aderezo", "aji de pollo", "empanada",
        "croissant", "sandwich", "tamal", "wantan", "tipakay",
        "estofado", "guiso", "arroz con pollo", "ensalada",
    ),
    "Pechuga de pollo": (
        "pierna", "muslo", "alita", "alas", "pescuezo", "higado",
        "corazon", "molleja", "menudencia", "molida", "jamon",
        "jamonada", "chicharron", "apanad", "nugget", "salchicha",
        "chorizo", "pavo", "pavita", "corte", "presas", "pata",
        "rollito", "strip", "milanesa", "dedito", "empanizad",
        "hamburguesa", "muslito", "pollada", "brasa", "asado",
        "rostizad", "hornead", "horno", "plancha", "parrilla",
        "parrillero", "caldo", "sopa", "sazonador", "sazonad",
        "marinad", "macerad", "aderezad", "sabor", "preparad",
        "elaborad", "rellen", "alimento para", "comida para", "gato",
        "perro", "mascota", "galleta", "disfraz", "aderezo", "empanada",
        "croissant", "sandwich", "tamal", "wantan", "tipakay",
        "estofado", "guiso", "ensalada",
    ),
    "Pescado bonito": ("lata", "aceite", "conserva", "filete",
                       "porcion"),
    "Cerdo": ("cecina", "mixta", "mostaza", "miel", "jamon",
              "salchicha", "chorizo", "hamburguesa", "apanad"),
    "Pechuga de pavo": (
        "pierna", "muslo", "entero", "alita", "alas", "pescuezo", "higado",
        "corazon", "molleja", "menudencia", "molida", "jamon", "jamonada",
        "chicharron", "apanad", "nugget", "salchicha", "chorizo", "pavita",
        "corte", "presas", "pata", "rollito", "strip", "milanesa", "dedito",
        "empanizad", "hamburguesa", "muslito", "pollada", "brasa", "asado",
        "rostizad", "broaster", "hornead", "horno", "plancha", "parrilla",
        "caldo", "sopa", "sazonador", "sazonad", "marinad", "macerad",
        "aderezad", "sabor", "preparad", "elaborad", "trozad", "piezas",
        "alimento para", "comida para", "gato", "perro", "mascota",
        "galleta", "disfraz", "aderezo", "empanada", "croissant",
        "sandwich", "tamal", "wantan", "tipakay", "estofado", "guiso",
        "ensalada", "vegano", "ahumad",
    ),
    "Res": ("ternero", "chanfainita"),
    "Queso fresco": (
        "edam", "belpaese", "andino", "mozzarella", "cottage", "oveja",
        "cabra", "azul", "parmesano", "gouda", "manchego", "brie",
        "camembert", "gruyere", "feta", "ricotta", "mascarpone",
        "postre", "burrata", "grattigiato", "gorgonzola", "provolone",
        "halloumi", "scamorza",
    ),
    "Palta fuerte": ("hass", "pasta", "smash", "guacamole", "aceite"),
    "Frijol grano seco": ("salmuera", "pasta", "spaghetti",
                          "fettuccine", "harina", "fideo"),
    "Frejol castilla": ("salmuera", "pasta", "spaghetti",
                        "fettuccine", "harina", "fideo", "lata"),
    "Frejol negro": ("salmuera", "pasta", "spaghetti",
                     "fettuccine", "harina", "fideo", "lata"),
    "Frejol california": ("salmuera", "pasta", "spaghetti",
                          "fettuccine", "harina", "fideo", "lata"),
    "Col": ("mix",),
    "Cebolla de cabeza": ("precocid", "picad", "aros"),
    "Choclo": ("desgranad", "baby", "bandeja"),
    "Espinaca": ("bebe", "baby"),
    "Lechuga": ("mix", "baby", "bebe"),
    "Acelga": ("precocid",),
    "Coliflor": ("precocid", "congelad"),
    "Brocoli": ("precocid", "congelad", "floretes"),
    "Vainita": ("precocid", "frozen", "en trozos"),
    "Yuca": ("precocid", "en trozos"),
    "Zanahoria": ("precocid", "mix", "baston", "congelad", "baby"),
    "Olluco": ("picad", "bandeja"),
    "Tomate": ("cherry",),
    "Pepino": ("pepinillo",),
    "Melon": ("pulpa", "en trozos", "bandeja", "congelad"),
    "Sandia": ("en trozos", "bandeja"),
    "Pina": ("en trozos", "lata", "congelad", "bandeja", "rodajas"),
    "Papaya": ("en trozos", "congelad", "mix", "fruta en trozos",
               "bandeja"),
    "Mango": ("en trozos", "congelad", "ensalada", "pulpa"),
    "Manzana": ("pulpa", "concentrado"),
    "Naranja": ("pure", "jugo", "nectar"),
    "Zapallo macre": ("bebe",),
}

ALIAS_EXTRA = {
    "Aceite vegetal": ("aceite de soya", "aceite vegetal de soya"),
    "Aceite de girasol": ("aceite girasol",),
    "Aceite de maiz": ("aceite maiz",),
    "Leche evaporada": ("leche entera evaporada", "leche light evaporada"),
    "Papa canchan": ("canchan",),
    "Frejol castilla": ("frijol castilla",),
    "Frejol negro": ("frijol negro",),
    "Frejol california": ("frijol california",),
    "Pechuga de pollo": ("pechuga", "suprema de pollo", "suprema"),
}


def normalizar(texto: str) -> str:
    limpio = unicodedata.normalize("NFKD", texto or "")
    limpio = "".join(c for c in limpio if not unicodedata.combining(c))
    limpio = "".join(c if c.isalnum() else " " for c in limpio.lower())
    return " ".join(limpio.split())


def _terminos() -> dict:
    terminos = {}
    for canonico, busqueda in TERMINOS.items():
        terminos.setdefault(canonico, set()).add(busqueda)
        terminos[canonico].add(canonico)
    for canonico, alternativa in FALLBACKS.items():
        terminos.setdefault(canonico, set()).add(alternativa)
    for canonico, alternativas in ALIAS_EXTRA.items():
        for alternativa in alternativas:
            terminos.setdefault(canonico, set()).add(alternativa)
    expandido = {}
    for canonico, conjunto in terminos.items():
        variantes = set()
        for termino in conjunto:
            normalizado = normalizar(termino)
            if not normalizado:
                continue
            variantes.add(normalizado)
            if normalizado.endswith("s"):
                variantes.add(normalizado[:-1])
        expandido[canonico] = sorted(variantes)
    return expandido


ALIAS = _terminos()


def _permitido(canonico: str, objetivo: str) -> bool:
    exclusiones = EXCLUSIONES_POR_CANONICO.get(canonico, ())
    if "FRESCOS" in PRODUCTO_CLASE.get(canonico, ()):
        exclusiones = tuple(exclusiones) + EXCLUSIONES_FRESCOS
    return not any(excluido in objetivo for excluido in exclusiones)


def _menciona_pollo(objetivo: str) -> bool:
    return any(
        re.search(r"(?<![a-z0-9])" + palabra + r"(?:s|es)?(?![a-z0-9])",
                  objetivo)
        for palabra in ("pollo", "pechuga", "suprema")
    )


def _menciona_pavo(objetivo: str) -> bool:
    return re.search(
        r"(?<![a-z0-9])pavo(?:s|es)?(?![a-z0-9])", objetivo) is not None


def _resolver_pollo(objetivo: str) -> str | None:
    es_pechuga = bool(re.search(
        r"(?<![a-z0-9])(pechuga|suprema)(?:s|es)?(?![a-z0-9])", objetivo))
    canonico = "Pechuga de pollo" if es_pechuga else "Pollo entero"
    return canonico if _permitido(canonico, objetivo) else None


def resolver_entidad(nombre: str) -> str | None:
    objetivo = normalizar(nombre)
    if not objetivo:
        return None
    if any(excluido in objetivo for excluido in EXCLUIDOS):
        return None
    if (_menciona_pollo(objetivo) and "higado" not in objetivo
            and not _menciona_pavo(objetivo)):
        return _resolver_pollo(objetivo)
    candidatos = []
    for canonico, alias in ALIAS.items():
        if not _permitido(canonico, objetivo):
            continue
        for termino in alias:
            patron = (r"(?<![a-z0-9])" + re.escape(termino)
                      + r"(?:s|es)?(?![a-z0-9])")
            if re.search(patron, objetivo):
                candidatos.append((len(termino), termino, canonico))
    if candidatos:
        candidatos.sort(key=lambda c: (-c[0], c[1], c[2]))
        return candidatos[0][2]
    tokens = [token for token in objetivo.split() if len(token) > 2]
    mejor = None
    puntaje = 0.0
    for canonico, alias in ALIAS.items():
        if not _permitido(canonico, objetivo):
            continue
        for termino in alias:
            partes = [parte for parte in termino.split() if len(parte) > 2]
            if not partes:
                continue
            ratios = [
                max((difflib.SequenceMatcher(None, parte, token).ratio()
                     for token in tokens), default=0.0)
                for parte in partes
            ]
            razon = min(ratios)
            if razon >= UMBRAL_FUZZY and razon > puntaje:
                puntaje, mejor = razon, canonico
    return mejor
