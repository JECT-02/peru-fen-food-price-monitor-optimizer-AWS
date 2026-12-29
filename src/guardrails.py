import re
import unicodedata

LONGITUD_MENSAJE_MAX = 1000
LONGITUD_CONTENIDO_MAX = 2000
MENSAJES_ESTADO_MAX = 10
NOTA_MAX = 500

CARACTERES_INVISIBLES = (
    "\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad",
)

MAPA_HOMOGLIFOS = str.maketrans({
    "\u0430": "a", "\u0410": "A", "\u0435": "e", "\u0415": "E",
    "\u043e": "o", "\u041e": "O", "\u0440": "p", "\u0420": "P",
    "\u0441": "c", "\u0421": "C", "\u0443": "y", "\u0423": "Y",
    "\u0445": "x", "\u0425": "X", "\u0456": "i", "\u0406": "I",
    "\u0458": "j", "\u0408": "J", "\u0455": "s", "\u0405": "S",
    "\u04bb": "h", "\u04ba": "H", "\u0501": "d", "\u0500": "D",
    "\u03bf": "o", "\u039f": "O", "\u03b1": "a", "\u0391": "A",
})

PATRON_ENLACE = re.compile(r"https?://|\[.*\]\(.*\)|<img", re.IGNORECASE)


def normalizar_entrada(texto: str) -> str:
    limpio = unicodedata.normalize("NFC", texto or "")
    for caracter in CARACTERES_INVISIBLES:
        limpio = limpio.replace(caracter, "")
    limpio = "".join(
        ch for ch in limpio if not (0xE0000 <= ord(ch) <= 0xE007F))
    limpio = limpio.translate(MAPA_HOMOGLIFOS)
    return " ".join(limpio.split())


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
    return {"ok": True, "motivo": None, "mensaje": mensaje_normalizado}


def validar_nota_redaccion(texto) -> str:
    if not isinstance(texto, str):
        return ""
    nota = normalizar_entrada(texto)[:NOTA_MAX]
    if not nota:
        return ""
    if PATRON_ENLACE.search(nota):
        return ""
    return nota


def validar_salida_mensaje(texto) -> bool:
    if not isinstance(texto, str) or not texto.strip():
        return False
    if len(texto) > 2000:
        return False
    if PATRON_ENLACE.search(texto):
        return False
    return True
