import json
import re
import unicodedata
from pathlib import Path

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
    "alimentacion", "alimento", "alimentos", "comida", "comidas", "comer",
    "cocina", "cocinar", "dieta", "nutricion", "receta", "recetas", "menu",
    "desayuno", "desayunar", "almuerzo", "almorzar", "cena", "cenar", "snack",
    "canasta", "compra", "comprar",
    "mercado", "papas", "arroz", "pollo", "huevo", "huevos", "leche",
    "fruta", "frutas", "verdura", "verduras", "azucar", "aceite", "pescado",
    "carne", "queso", "pan", "avena", "quinua", "lenteja", "frijol", "garbanzo",
    "caloria", "calorias", "kcal", "proteina", "proteinas", "nutriente",
    "nutrientes", "hierro", "calcio", "vitamina", "vitaminas", "carbohidrato",
    "carbohidratos", "grasa", "grasas", "ingrediente", "ingredientes",
    "alergia", "alergias", "alergico", "musculo", "ahorrar",
    "precio", "precios", "presupuesto",
)

TEMAS_CONTEXTO = (
    "presupuesto", "precio", "precios", "peso", "estatura", "kg", "gramos",
    "cm", "centimetros", "edad", "anos", "anios", "actividad", "fisica",
    "objetivo", "ahorrar", "masa", "soles", "semana", "semanal", "dias", "dia",
    "varon", "mujer", "sedentario", "ligero", "moderado", "mido", "plan",
)

SUFIJO_PLAN = (
    r"(?:\s+(?:semanal|alimentario|de\s+alimentacion|de\s+comidas|"
    r"de\s+dieta|de\s+\d+\s+dias))?"
)

FRASES_DIETA = (
    r"^(quiero|necesito|dame|hazme|armame|arma|haz)\s+(mi\s+|un\s+)?plan"
    + SUFIJO_PLAN + r"$",
    r"^hola[,!\s]+(quiero|necesito|dame|arma|armar|haz|hazme|armame)\s+"
    r"(mi\s+|un\s+)?plan" + SUFIJO_PLAN + r"$",
    r"\b(mi|del|el)\s+plan" + SUFIJO_PLAN + r"$",
    r"\bplan\s+(semanal|semana|alimentario|de\s+alimentacion|de\s+comidas|"
    r"de\s+dieta)(?:\s+de\s+\d+\s+dias)?$",
    r"\b(bajar|perder|controlar|reducir|ganar)\s+(de\s+)?peso\b",
    r"\bmi\s+peso\b",
    r"\b(masa\s+muscular|ganar\s+masa|bajar\s+grasa|perder\s+grasa)\b",
    r"^(hola|buenas(?:\s+(?:tardes|noches))?|buenos\s+dias)[,!\s]+"
    r"(quiero|necesito)\s+ayuda(?:\s+con\s+(?:mi\s+|el\s+)?plan"
    + SUFIJO_PLAN + r")?$",
    r"\b(comer|cocinar|comprar|precio|precios|kilo|kilos|kilogramos|gramos|"
    r"plato|receta|canasta|mercado|sopa|guiso|pure|sancochad[ao]|frit[ao]|"
    r"hervid[ao])\b.*\bpapa\b",
    r"\bpapa\b.*\b(comer|cocinar|comprar|precio|precios|kilo|kilos|"
    r"kilogramos|gramos|plato|receta|canasta|mercado|sopa|guiso|pure|"
    r"sancochad[ao]|frit[ao]|hervid[ao])\b",
)

TEMAS_SEGUIMIENTO = (
    "anos", "anios", "edad", "peso", "kg", "kilos", "kilogramos", "gramos",
    "cm", "centimetros", "metros", "estatura", "mido", "mides", "actividad",
    "sedentario", "ligero", "moderado", "alto", "alergia", "alergias",
    "alergico", "exclusion", "exclusiones", "presupuesto", "soles", "semana",
    "semanal", "dias", "objetivo", "ahorrar", "musculo", "masa", "varon",
    "mujer", "hombre", "ninguna", "ninguno", "continuar", "siguiente",
    "confirmo", "acepto",
)

TEMAS_DATOS_ASISTENTE = (
    "edad", "anos", "anios", "peso", "kg", "kilos", "kilogramos", "estatura",
    "cm", "centimetros", "metros", "mides", "actividad", "presupuesto",
    "soles", "semana", "dias", "objetivo", "alergia", "alergias", "sexo",
    "varon", "mujer", "hombre", "exclusiones",
)

FRASES_SEGUIMIENTO = (
    r"^(dame|necesito|quiero)\s+mas\s+(datos|informacion|detalles)"
    r"(\s+(del|de\s+mi)\s+(plan|dieta|canasta))?[\s!?.,]*$",
    r"^que\s+me\s+(recomiendas|sugieres|aconsejas)"
    r"(\s+para\s+(comer|mi\s+dieta|mi\s+plan))?[\s!?.,]*$",
)

AFIRMACION_CORTA = re.compile(
    r"^(si|no|ok|listo|claro|entendido|continuar|siguiente|confirmo|acepto|"
    r"ninguna|ninguno|de\s+acuerdo)[\s!.,]*$", re.IGNORECASE)

UNIDAD_MEDIDA = (
    r"(?:anos|anios|kg|kilos|kilogramos|gramos|g|cm|centimetros|metros|m|"
    r"soles|dias)"
)
RESPUESTA_NUMERICA = re.compile(
    r"^(?=.*\d)\s*\d+(?:[.,]\d+)?\s*" + UNIDAD_MEDIDA + r"?"
    r"(?:\s+\d+(?:[.,]\d+)?\s*" + UNIDAD_MEDIDA + r"?)*[\s!?.,]*$")

SALUDO_INICIAL = re.compile(
    r"^(?:(?:hola|buenas(?:\s+(?:tardes|noches))?|buenos\s+dias|gracias|"
    r"saludos?)[\s!.,]*)+$", re.IGNORECASE)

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


def _contiene_termino(bajo: str, termino: str) -> bool:
    return bool(re.search(
        r"(?<![a-z0-9])" + re.escape(termino) + r"(?![a-z0-9])", bajo))


def tema_de_dieta(texto: str) -> bool:
    bajo = _sin_tildes(normalizar_entrada(texto))
    if not bajo:
        return False
    if SALUDO_INICIAL.match(bajo):
        return True
    if any(_contiene_termino(bajo, tema) for tema in TEMAS_DIETA):
        return True
    if any(re.search(frase, bajo) for frase in FRASES_DIETA):
        return True
    contexto = {tema for tema in TEMAS_CONTEXTO
                if _contiene_termino(bajo, tema)}
    return len(contexto) >= 2


def es_seguimiento_dieta(texto: str) -> bool:
    bajo = _sin_tildes(normalizar_entrada(texto))
    if not bajo:
        return False
    if AFIRMACION_CORTA.match(bajo):
        return True
    if any(re.search(frase, bajo) for frase in FRASES_SEGUIMIENTO):
        return True
    return any(_contiene_termino(bajo, termino)
               for termino in TEMAS_SEGUIMIENTO)


def _ultimo_asistente_pide_datos(mensajes: list) -> bool:
    for item in reversed(mensajes):
        if item.get("role") != "assistant":
            continue
        texto = _sin_tildes(normalizar_entrada(
            str(item.get("content", ""))))
        if not texto:
            return False
        pregunta = "?" in texto or bool(re.search(
            r"\b(dime|decime|indica(?:me)?|cuentame|contame|senala(?:me)?|"
            r"necesito|dame|cual|cuales|cuanto|cuanta|cuantos|cuantas)\b",
            texto))
        dato = any(_contiene_termino(texto, termino)
                   for termino in TEMAS_DATOS_ASISTENTE)
        return pregunta and dato
    return False


PATRON_OPCION = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+\S")
PATRON_OPCION_EN_LINEA = re.compile(
    r"(?:^|(?<=\s))(?:[-*\u2022]|\d+[.)])\s+\S")
PATRONES_FUERA_DE_ALCANCE = (
    r"\b(embarazad[ao]|embarazo|gestante|gestacion|pre[nñ]ada|lactancia|"
    r"lactando|amamantando|amamantar)\b",
    r"\b(diabetes|diabetic[ao]|hipertension|hipertens[ao]|celiaqu[ia]|"
    r"celiaco|anemia|asma|epilepsia|vih|hepatitis|tuberculosis|lupus|artritis|"
    r"osteoporosis|hipoglucemia|enfermedad renal|insuficiencia renal|"
    r"cancer|quimioterapia|hipotiroidismo|hipertiroidismo|anorexia|bulimia|"
    r"cirugia bariatrica|infarto|embolia)\b",
    r"\b(tengo|padezco|sufro\s+de|me\s+duele|ataque\s+de|diagnosticad[oa]\s+"
    r"(?:con|de))\s+(?:una\s+)?gota\b(?!\s+de\b)",
    r"\b(enfermedad|trastorno)\s+(cardiaca|renal|hepatica|tiroidea|"
    r"metabolica|respiratoria|cronica)\b",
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
        if (item.get("role") == "user"
                and detectar_fuera_de_alcance(item.get("content", ""))):
            return {"ok": False, "motivo": "fuera_de_alcance",
                    "mensaje": mensaje_normalizado}

    historial = " ".join(
        str(item.get("content", "")) for item in mensajes)
    if not tema_de_dieta(mensaje_normalizado):
        bajo_mensaje = _sin_tildes(mensaje_normalizado)
        respuesta_datos = (
            RESPUESTA_NUMERICA.match(bajo_mensaje)
            and _ultimo_asistente_pide_datos(mensajes))
        if not (tema_de_dieta(historial)
                and (es_seguimiento_dieta(mensaje_normalizado)
                     or respuesta_datos)):
            return {"ok": False, "motivo": "fuera_de_tema",
                    "mensaje": mensaje_normalizado}
    return {"ok": True, "motivo": None, "mensaje": mensaje_normalizado}


TEMAS_NOTA = (
    "picante", "sal", "azucar", "dulce", "sabor", "condimento", "condimentos",
    "vegetariano", "vegetariana", "vegano", "vegana", "preparacion", "coccion",
    "hervido", "frito", "horno", "parrilla", "sopa", "guiso", "ensalada",
    "desayuno", "desayunos", "almuerzo", "almuerzos", "cena", "cenas",
    "receta", "recetas", "comida", "comidas", "alimento", "alimentos",
    "alimentacion", "papa", "papas", "arroz", "pollo", "carne", "cerdo",
    "pescado", "pescados", "marisco", "mariscos", "huevo", "huevos", "leche",
    "lacteos", "queso", "fruta", "frutas", "verdura", "verduras", "legumbre",
    "legumbres", "cebolla", "tomate", "pan", "avena", "quinua", "gluten",
    "lactosa", "alergia", "alergias", "porcion", "porciones", "plato",
    "platos", "grande", "grandes", "pequeno", "pequena", "pequenos",
    "pequenas", "semanal", "bebida", "bebidas", "postre", "postres",
    "menu", "plan", "desayunar", "almorzar", "cenar", "comer", "cocinar",
    "compra", "canasta", "precio", "precios", "presupuesto",
    "dieta", "dietas", "ligero", "ligera", "ligeros", "ligeras",
    "saludable", "saludables", "casero", "casera", "caseros", "caseras",
    "estilo", "estilos",
    "hecho", "hecha", "hechos", "hechas", "crudo", "cruda", "cocido",
    "cocida", "fresco", "fresca", "frescos", "frescas", "natural",
    "naturales", "variado", "variada", "balanceado", "balanceada",
    "economico", "economica", "barato", "barata", "sencillo", "sencilla",
    "rapido", "rapida", "facil", "faciles", "tradicional", "peruano",
    "peruana", "proteina", "proteinas", "carbohidrato", "carbohidratos",
    "grasa", "grasas", "fibra", "vitamina", "vitaminas", "caliente",
    "frio", "fria", "rico", "rica", "ricos", "ricas", "sabroso", "sabrosa",
)

CONECTORES_NOTA = (
    "sin", "con", "mas", "menos", "poco", "muy", "para", "por", "favor",
    "prefiero", "prefiere", "preferir", "quiero", "queremos", "evitar",
    "no", "si", "de", "del", "la", "el", "los", "las", "un", "una", "unos",
    "unas", "y", "o", "a", "al", "en", "que", "me", "gusta", "gustan",
    "se", "lo", "le", "solo", "sola", "bastante", "algo", "nada", "todo",
    "todos", "todas", "como", "mi", "mis", "su", "sus", "nuestro",
    "nuestra", "este", "esta", "estos", "estas",
)

CONDIMENTOS_NOTA = (
    "pimienta", "comino", "ajo", "limon", "palta", "aji", "cilantro",
    "oregano", "vinagre", "canela", "mostaza", "caldo", "cubito", "cubitos",
    "laurel", "clavo", "nuez", "moscada", "jengibre", "kion", "sillao",
    "soya", "salsa", "mantequilla", "manteca", "miel", "sal", "aceite",
    "condimento", "condimentos", "hierba", "hierbas", "especia", "especias",
)

_TEMAS_NOTA_CACHE = None


def _temas_nota() -> set:
    global _TEMAS_NOTA_CACHE
    if _TEMAS_NOTA_CACHE is not None:
        return _TEMAS_NOTA_CACHE
    permitidas = (set(TEMAS_NOTA) | set(CONDIMENTOS_NOTA)
                  | set(CONECTORES_NOTA))
    try:
        ruta = (Path(__file__).resolve().parents[1] / "data"
                / "catalogo_nutricional.json")
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        for entrada in datos.get("alimentos", []):
            nombre = _sin_tildes(normalizar_entrada(
                str(entrada.get("nombre") or "")))
            permitidas.update(re.findall(r"[a-z0-9]+", nombre))
    except (OSError, ValueError):
        pass
    _TEMAS_NOTA_CACHE = permitidas
    return permitidas


def _nota_en_ambito(texto: str) -> bool:
    bajo = _sin_tildes(normalizar_entrada(texto))
    permitidas = _temas_nota()
    tokens = re.findall(r"[a-z0-9]+", bajo)
    if not tokens:
        return False
    for token in tokens:
        if token.isdigit() or token in permitidas:
            continue
        if token.endswith("es") and token[:-2] in permitidas:
            continue
        if token.endswith("s") and token[:-1] in permitidas:
            continue
        return False
    return True


def validar_nota_redaccion(texto) -> str:
    if not isinstance(texto, str):
        return ""
    nota = normalizar_entrada(texto)[:NOTA_MAX]
    if not nota:
        return ""
    if detectar_inyeccion(nota):
        return ""
    if detectar_fuera_de_alcance(nota):
        return ""
    if not _nota_en_ambito(nota):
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
