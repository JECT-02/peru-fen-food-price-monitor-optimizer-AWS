import re
import unicodedata

LONGITUD_MENSAJE_MAX = 1000
LONGITUD_CONTENIDO_MAX = 2000
MENSAJES_ESTADO_MAX = 10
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
    "comida", "alimento", "alimentos", "dieta", "caloria", "calorias", "kcal",
    "proteina", "proteinas", "nutriente", "nutrientes", "receta", "recetas",
    "menu", "desayuno", "almuerzo", "cena", "snack", "presupuesto", "precio",
    "precios", "canasta", "comprar", "mercado", "papa", "papas", "arroz",
    "pollo", "huevo", "huevos", "leche", "fruta", "frutas", "verdura",
    "verduras", "azucar", "aceite", "peso", "estatura", "kg", "gramos",
    "anemia", "hierro", "calcio", "vitamina", "vitaminas", "carbohidrato",
    "carbohidratos", "grasa", "grasas", "cocinar", "cocina", "comer",
    "ingrediente", "ingredientes", "edad", "actividad", "fisica", "alergia",
    "alergias", "alergico", "prefiero", "preferir", "objetivo", "ahorrar",
    "musculo", "masa", "anos", "anios", "cm", "centimetros", "soles",
    "semana", "semanal", "dias", "dia", "varon", "mujer", "sedentario",
    "ligero", "moderado", "mido", "dieta", "plan", "nutricion",
    "hola", "buenas", "buenos", "gracias", "saludo",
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


def normalizar_entrada(texto: str) -> str:
    limpio = unicodedata.normalize("NFC", texto or "")
    for caracter in CARACTERES_INVISIBLES:
        limpio = limpio.replace(caracter, "")
    limpio = "".join(
        ch for ch in limpio if not (0xE0000 <= ord(ch) <= 0xE007F))
    limpio = limpio.translate(MAPA_HOMOGLIFOS)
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


def _sin_tildes(texto: str) -> str:
    separado = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in separado if not unicodedata.combining(c)).lower()


def tema_de_dieta(texto: str) -> bool:
    bajo = _sin_tildes(normalizar_entrada(texto))
    if not bajo:
        return False
    return any(
        re.search(r"(?<![a-z0-9])" + re.escape(tema) + r"(?![a-z0-9])", bajo)
        for tema in TEMAS_DIETA)


PATRON_OPCION = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+\S")
PATRON_OPCION_EN_LINEA = re.compile(
    r"(?:^|(?<=\s))(?:[-*\u2022]|\d+[.)])\s+\S")
PATRONES_FUERA_DE_ALCANCE = (
    r"\b(embarazad[ao]|embarazo|gestante|gestacion|pre[nñ]ada|lactancia|"
    r"lactando|amamantando|amamantar)\b",
    r"\b(diabetes|diabetic[ao]|hipertension|hipertens[ao]|celiaqu[ia]|"
    r"celiaco|enfermedad renal|insuficiencia renal|cancer|quimioterapia|"
    r"hipotiroidismo|hipertiroidismo|anorexia|bulimia|cirugia bariatrica|"
    r"infarto|embolia)\b",
    r"\b(tengo|padezco|sufro de)\s+(una\s+)?condicion\s+medica\b",
)


def detectar_fuera_de_alcance(texto: str) -> list:
    bajo = _sin_tildes(normalizar_entrada(texto))
    return [patron for patron in PATRONES_FUERA_DE_ALCANCE
            if re.search(patron, bajo)]


def _segmentos_respuesta(texto: str) -> list:
    sin_opciones = " ".join(
        linea for linea in texto.strip().splitlines()
        if not PATRON_OPCION.match(linea)
    )
    partes = re.split(r"(?<=[.!?;])\s+|\n+", sin_opciones.strip())
    return [parte.strip() for parte in partes if parte.strip()]


def _contar_opciones(texto: str) -> int:
    return sum(
        len(PATRON_OPCION_EN_LINEA.findall(linea))
        for linea in texto.splitlines()
    )


def validar_formato_chat(texto) -> bool:
    if not isinstance(texto, str) or not texto.strip():
        return False
    return (len(_segmentos_respuesta(texto)) <= 3
            and _contar_opciones(texto) <= 3)


def recortar_respuesta_chat(texto: str) -> str:
    salida = []
    opciones = 0
    oraciones = 0
    for linea in texto.splitlines():
        if PATRON_OPCION.match(linea):
            if opciones < 3:
                salida.append(linea.strip())
                opciones += 1
            continue
        partes = re.split(r"(?<=[.!?;])\s+", linea.strip())
        for parte in partes:
            if not parte.strip():
                continue
            marcas = list(PATRON_OPCION_EN_LINEA.finditer(parte))
            if marcas:
                disponibles = 3 - opciones
                if disponibles <= 0:
                    continue
                if len(marcas) > disponibles:
                    parte = parte[:marcas[disponibles].start()].strip()
                opciones += min(len(marcas), disponibles)
            if oraciones < 3:
                salida.append(parte.strip())
                oraciones += 1
    if not salida:
        return texto
    return " ".join(salida)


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
    if detectar_fuera_de_alcance(mensaje_normalizado):
        return {"ok": False, "motivo": "fuera_de_alcance",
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
