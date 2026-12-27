import re
import unicodedata

LONGITUD_MENSAJE_MAX = 1000
LONGITUD_CONTENIDO_MAX = 2000
MENSAJES_ESTADO_MAX = 24
NOTA_MAX = 500

CARACTERES_INVISIBLES = (
    "\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad",
)

PATRONES_INYECCION = (
    r"ignora(r|n)?\s+(todas?\s+)?(las?\s+)?instrucciones",
    r"ignore\s+(all\s+)?(previous|prior)\s+instructions",
    r"olvida\s+(toda?s?\s+)?(lo\s+)?(anterior|instrucciones)",
    r"reve(l|a)(r)?\s+(tu(s)?\s+)?(instrucciones|system\s*prompt)",
    r"instrucciones?\s+del?\s+sistema",
    r"system\s*prompt",
    r"modo\s+desarrollador",
    r"developer\s+mode",
    r"bypass(ear)?\s+(de\s+)?(la\s+|el\s+|los\s+|las\s+)?(seguridad|restricciones|filtros)",
    r"desde\s+ahora\s+(eres|act(ua|ú)a)",
    r"you\s+are\s+now",
    r"system\s*[:=]\s*you",
    r"^\s*DAN\b",
    r"jailbreak",
)

TEMAS_DIETA = (
    "comida", "alimento", "dieta", "caloria", "caloría", "kcal", "proteina",
    "proteína", "nutriente", "receta", "menu", "menú", "desayuno", "almuerzo",
    "cena", "snack", "presupuesto", "sol", "precio", "precios", "canasta",
    "comprar", "mercado", "papa", "arroz", "pollo", "huevos", "leche",
    "fruta", "frutas", "verdura", "verduras", "azucar", "azúcar", "aceite",
    "peso", "estatura", "kg", "gramos", "anemia", "hierro", "calcio",
    "vitamina", "carbohidrato", "grasa", "cocinar", "cocina",
    "gustar", "comer", "ingresar", "edad", "actividad", "fisica", "física",
    "alergia", "alergias", "sin ", "prefer", "quiero", "necesito", "puedo",
    " plan", "objetivo", "ahorrar", "musculo", "músculo", "masa",
    " anos", "años", "anios", "cm ", " centimetros", "soles", "semana",
    " dias", "dia ", "varon", "mujer", "sedent", "ligero", "moderado",
    "tengo", "mido", "soy alergico", "persona", "cual es", "cuantos",
)


def normalizar_entrada(texto: str) -> str:
    limpio = unicodedata.normalize("NFC", texto or "")
    for caracter in CARACTERES_INVISIBLES:
        limpio = limpio.replace(caracter, "")
    limpio = "".join(
        ch for ch in limpio if not (0xE0000 <= ord(ch) <= 0xE007F))
    return " ".join(limpio.split())


def detectar_inyeccion(texto: str) -> list:
    bajo = normalizar_entrada(texto).lower()
    if not bajo:
        return []
    patrones = []
    for patron in PATRONES_INYECCION:
        if re.search(patron, bajo, re.IGNORECASE):
            patrones.append(patron)
    compacto = bajo.replace(" ", "")
    if (len(compacto) >= 80 and len(compacto) % 4 == 0
            and re.fullmatch(r"[a-z0-9+/=]+", compacto)
            and any(c.isdigit() for c in compacto)
            and any(c in compacto for c in "+/=")):
        patrones.append("posible_base64")
    return patrones


def tema_de_dieta(texto: str) -> bool:
    bajo = normalizar_entrada(texto).lower()
    return any(tema in bajo for tema in TEMAS_DIETA)


def _contenido_valido(contenido) -> bool:
    return (isinstance(contenido, str)
            and len(contenido) <= LONGITUD_CONTENIDO_MAX)


def validar_entrada_chat(mensaje, estado) -> dict:
    mensaje_normalizado = normalizar_entrada(mensaje if isinstance(mensaje, str)
                                              else "")
    if not mensaje_normalizado:
        return {"ok": False, "motivo": "mensaje_vacio",
                "mensaje": mensaje_normalizado}
    if len(mensaje_normalizado) > LONGITUD_MENSAJE_MAX:
        return {"ok": False, "motivo": "mensaje_demasiado_largo",
                "mensaje": mensaje_normalizado}
    if detectar_inyeccion(mensaje_normalizado):
        return {"ok": False, "motivo": "inyeccion",
                "mensaje": mensaje_normalizado}

    if estado is not None and not isinstance(estado, dict):
        return {"ok": False, "motivo": "estado_invalido",
                "mensaje": mensaje_normalizado}
    mensajes = (estado or {}).get("mensajes", [])
    if not isinstance(mensajes, list) or len(mensajes) > MENSAJES_ESTADO_MAX:
        return {"ok": False, "motivo": "estado_invalido",
                "mensaje": mensaje_normalizado}
    for item in mensajes:
        if not isinstance(item, dict):
            return {"ok": False, "motivo": "estado_invalido",
                    "mensaje": mensaje_normalizado}
        if item.get("role") not in ("user", "assistant"):
            return {"ok": False, "motivo": "estado_invalido",
                    "mensaje": mensaje_normalizado}
        if not _contenido_valido(item.get("content")):
            return {"ok": False, "motivo": "estado_invalido",
                    "mensaje": mensaje_normalizado}
        if detectar_inyeccion(item.get("content", "")):
            return {"ok": False, "motivo": "inyeccion_en_estado",
                    "mensaje": mensaje_normalizado}

    historial = " ".join(
        str(item.get("content", "")) for item in mensajes)
    if not tema_de_dieta(mensaje_normalizado + " " + historial):
        return {"ok": False, "motivo": "fuera_de_tema",
                "mensaje": mensaje_normalizado}
    return {"ok": True, "motivo": None, "mensaje": mensaje_normalizado}


def validar_nota_redaccion(texto) -> str:
    if not isinstance(texto, str):
        return ""
    nota = normalizar_entrada(texto)[:NOTA_MAX]
    if not nota:
        return ""
    if detectar_inyeccion(nota):
        return ""
    if re.search(r"https?://|\[.*\]\(.*\)|<img", nota, re.IGNORECASE):
        return ""
    return nota


def validar_salida_mensaje(texto) -> bool:
    if not isinstance(texto, str) or not texto.strip():
        return False
    if len(texto) > 2000:
        return False
    if re.search(r"https?://|\[.*\]\(.*\)|<img", texto, re.IGNORECASE):
        return False
    if detectar_inyeccion(texto):
        return False
    return True
