import difflib
import re
import unicodedata

from src.catalogo import FALLBACKS, TERMINOS

UMBRAL_FUZZY = 0.6

EXCLUIDOS = (
    "atun", "jugo", "yogurt", "mermelada", "galleta",
    "crema de leche", "cebolla china", "zapallo italiano", "zapallo loche",
    "papa color", "papa huamantanga", "papa negra andina",
    "papa peruanita", "papa unica", "papa yungay",
)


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


def resolver_entidad(nombre: str) -> str | None:
    objetivo = normalizar(nombre)
    if not objetivo:
        return None
    if any(excluido in objetivo for excluido in EXCLUIDOS):
        return None
    candidatos = []
    for canonico, alias in ALIAS.items():
        for termino in alias:
            patron = (r"(?<![a-z0-9])" + re.escape(termino)
                      + r"(?:s|es)?(?![a-z0-9])")
            if re.search(patron, objetivo):
                candidatos.append((len(termino), termino, canonico))
    if candidatos:
        candidatos.sort(key=lambda c: (-c[0], c[1], c[2]))
        return candidatos[0][2]
    mejor = None
    puntaje = 0.0
    for canonico, alias in ALIAS.items():
        for termino in alias:
            razon = difflib.SequenceMatcher(None, objetivo, termino).ratio()
            if razon >= UMBRAL_FUZZY and razon > puntaje:
                puntaje, mejor = razon, canonico
    return mejor
