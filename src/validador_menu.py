import math
import re
import unicodedata

MARGEN_TOLERANCIA = 0.02
PESO_ABARROTE_MAX = 100
MAX_PASOS_COMIDA = 4

ABARROTES = (
    "sal", "pimienta", "comino", "oregano", "orégano", "vinagre",
    "especias", "hierbas", "palillo", "canela", "curry", "ajo",
    "ajo en polvo", "aceite", "agua", "merquen", "mostaza", "caldo",
    "cubitos",
)


def es_abarrote(nombre: str) -> bool:
    bajo = normalizar_nombre(nombre)
    return any(
        re.search(
            r"(?<![a-z0-9])" + re.escape(normalizar_nombre(termino))
            + r"(?![a-z0-9])",
            bajo)
        for termino in ABARROTES
    )


def normalizar_nombre(texto) -> str:
    separado = unicodedata.normalize("NFKD", str(texto or ""))
    sin_tildes = "".join(c for c in separado if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def receta_usada(receta: dict, nombres_comidas: list) -> bool:
    nombre = normalizar_nombre(receta.get("nombre"))
    if not nombre:
        return False
    tokens_receta = set(nombre.split())
    for comida in nombres_comidas:
        if nombre in comida:
            return True
        if (len(tokens_receta) >= 2
                and tokens_receta <= set(comida.split())):
            return True
    return False


CLAVES_MENU = ("dias",)
CLAVES_DIA = ("comidas",)
CLAVES_COMIDA = ("nombre", "ingredientes", "pasos")


def _claves_no_permitidas(datos: dict, permitidas: tuple) -> list:
    return [clave for clave in datos if clave not in permitidas]


def _ingredientes_de_canasta(ingredientes: dict) -> dict:
    resultado = {}
    if not isinstance(ingredientes, dict):
        return resultado
    for nombre, gramos in ingredientes.items():
        if es_abarrote(nombre):
            continue
        if (isinstance(gramos, bool)
                or not isinstance(gramos, (int, float))
                or not math.isfinite(gramos)):
            continue
        resultado[normalizar_nombre(nombre)] = float(gramos)
    return resultado


def _validar_reparto(menu: dict, reparto: list) -> list:
    problemas = []
    esperadas = []
    for comida in reparto:
        if not isinstance(comida, dict):
            continue
        esperadas.append({
            "nombre": normalizar_nombre(comida.get("nombre")),
            "ingredientes": {
                normalizar_nombre(nombre): float(gramos)
                for nombre, gramos in (comida.get("ingredientes") or {}).items()
                if isinstance(nombre, str)
            },
        })
    if not esperadas:
        return problemas
    for numero_dia, dia in enumerate(menu.get("dias", []), start=1):
        if not isinstance(dia, dict):
            continue
        comidas = dia.get("comidas")
        if not isinstance(comidas, list):
            continue
        if len(comidas) != len(esperadas):
            problemas.append(
                f"dia {numero_dia}: el menu tiene {len(comidas)} comidas y "
                f"el reparto pide {len(esperadas)}")
        usadas = set()
        for comida in comidas:
            if not isinstance(comida, dict):
                continue
            actuales = _ingredientes_de_canasta(comida.get("ingredientes"))
            indice_correcto = None
            for indice, esperada in enumerate(esperadas):
                if indice in usadas:
                    continue
                if (set(actuales) == set(esperada["ingredientes"])
                        and all(
                            abs(actuales[nombre] - gramos)
                            <= max(1.0, gramos * MARGEN_TOLERANCIA)
                            for nombre, gramos in esperada[
                                "ingredientes"].items())):
                    indice_correcto = indice
                    break
            if indice_correcto is None:
                problemas.append(
                    f"dia {numero_dia}: la comida "
                    f"{comida.get('nombre')} no coincide con el reparto "
                    f"asignado")
                continue
            usadas.add(indice_correcto)
        for indice, esperada in enumerate(esperadas):
            if indice not in usadas:
                problemas.append(
                    f"dia {numero_dia}: falta la comida asignada "
                    f"{esperada['nombre']}")
    return problemas


FRUTAS_DULCES = (
    "sandia", "melon", "platano", "manzana", "naranja", "mango", "papaya",
    "pina", "mandarina", "guayaba",
)
LEGUMBRES = (
    "lenteja", "frejol", "frijol", "garbanzo", "arveja", "haba", "tarhui",
)
CARNES = ("pavo", "pollo", "res", "cerdo", "higado", "pescado", "bonito")
VERBOS_COCCION = (
    "cocer", "cocinar", "sancochar", "hervir", "dorar", "saltear", "guisar",
    "asar", "plancha", "freir", "sofreir", "preparar", "calentar",
)


def _contiene_termino(texto: str, termino: str) -> bool:
    return re.search(
        r"(?<![a-z0-9])" + re.escape(termino) + r"(?![a-z0-9])",
        texto) is not None


def _problemas_coherencia(menu: dict) -> list:
    problemas = []
    for numero_dia, dia in enumerate(menu.get("dias", []), start=1):
        if not isinstance(dia, dict):
            continue
        for comida in dia.get("comidas", []) or []:
            if not isinstance(comida, dict):
                continue
            ingredientes = [
                normalizar_nombre(nombre)
                for nombre in (comida.get("ingredientes") or {})
                if isinstance(nombre, str)
            ]
            pasos = comida.get("pasos")
            pasos_norm = [
                normalizar_nombre(paso) for paso in pasos
                if isinstance(paso, str)
            ] if isinstance(pasos, list) else []
            texto_pasos = " ".join(pasos_norm)
            texto_nombre = normalizar_nombre(comida.get("nombre"))
            tiene_fruta = any(
                any(_contiene_termino(nombre, fruta)
                    for fruta in FRUTAS_DULCES)
                for nombre in ingredientes)
            tiene_queso = any("queso" in nombre for nombre in ingredientes)
            tiene_legumbre = any(
                any(_contiene_termino(nombre, legumbre)
                    for legumbre in LEGUMBRES)
                for nombre in ingredientes)
            tiene_carne = any(
                any(_contiene_termino(nombre, carne) for carne in CARNES)
                for nombre in ingredientes)
            tiene_huevo = any("huevo" in nombre for nombre in ingredientes)
            tiene_palta = any("palta" in nombre for nombre in ingredientes)
            tiene_azucar = any("azucar" in nombre for nombre in ingredientes)
            menciona_sal = _contiene_termino(texto_pasos, "sal")
            verbos_mezcla = ("mezclar", "mezcle", "mezcla", "revuelv",
                             "batir", "licuar")
            menciona_mezcla = any(
                termino in texto_pasos for termino in verbos_mezcla)
            es_postre = ("postre" in texto_nombre
                         or "postre" in texto_pasos)
            mezcla_fruta_queso = any(
                "queso" in paso
                and any(_contiene_termino(paso, fruta)
                        for fruta in FRUTAS_DULCES)
                and any(termino in paso for termino in verbos_mezcla)
                for paso in pasos_norm)
            if tiene_fruta and tiene_legumbre:
                problemas.append(
                    f"dia {numero_dia}: {comida.get('nombre')} mezcla fruta "
                    "con legumbre")
            if tiene_fruta and tiene_carne and not es_postre:
                problemas.append(
                    f"dia {numero_dia}: {comida.get('nombre')} mezcla fruta "
                    "con carne sin presentarla como postre")
            if tiene_fruta and tiene_queso:
                if "ensalada" in texto_nombre:
                    problemas.append(
                        f"dia {numero_dia}: {comida.get('nombre')} presenta "
                        "fruta con queso como ensalada")
                if mezcla_fruta_queso:
                    problemas.append(
                        f"dia {numero_dia}: la fruta con queso debe servirse "
                        "por separado, sin mezclar")
            if (tiene_fruta or tiene_azucar) and menciona_sal:
                problemas.append(
                    f"dia {numero_dia}: no se agrega sal a frutas ni a "
                    "preparaciones dulces")
            if "ensalada dulce" in texto_nombre:
                problemas.append(
                    f"dia {numero_dia}: {comida.get('nombre')} es una "
                    "combinacion incoherente")
            if tiene_legumbre and tiene_palta and menciona_mezcla:
                problemas.append(
                    f"dia {numero_dia}: la palta debe servirse aparte y no "
                    "mezclarse con legumbres")
            if (tiene_carne or tiene_huevo or tiene_legumbre):
                if not any(_contiene_termino(texto_pasos, verbo)
                           for verbo in VERBOS_COCCION):
                    problemas.append(
                        f"dia {numero_dia}: {comida.get('nombre')} debe "
                        "indicar la coccion de carnes, huevos o legumbres")
    return problemas


def _problemas_mismo_plato(menu: dict, nota_redaccion: str) -> list:
    from src.reparto_comidas import es_preferencia_mismo_desayuno_almuerzo
    if not es_preferencia_mismo_desayuno_almuerzo(nota_redaccion):
        return []
    problemas = []
    for numero_dia, dia in enumerate(menu.get("dias", []), start=1):
        if not isinstance(dia, dict):
            continue
        comidas = [
            comida for comida in (dia.get("comidas") or [])
            if isinstance(comida, dict)
        ]
        if len(comidas) < 2:
            continue
        primera, segunda = comidas[0], comidas[1]
        nombre_primera = normalizar_nombre(primera.get("nombre"))
        nombre_segunda = normalizar_nombre(segunda.get("nombre"))
        if not nombre_primera or nombre_primera != nombre_segunda:
            problemas.append(
                f"dia {numero_dia}: la preferencia pide el mismo plato en "
                "desayuno y almuerzo")
        pasos_primera = [
            normalizar_nombre(paso) for paso in (primera.get("pasos") or [])
            if isinstance(paso, str)
        ]
        pasos_segunda = [
            normalizar_nombre(paso) for paso in (segunda.get("pasos") or [])
            if isinstance(paso, str)
        ]
        if pasos_primera != pasos_segunda:
            problemas.append(
                f"dia {numero_dia}: el mismo plato debe repetir los mismos "
                "pasos en desayuno y almuerzo")
    return problemas


def _problemas_preferencia_rapida(menu: dict, nota_redaccion: str) -> list:
    from src.reparto_comidas import es_preferencia_rapida
    if not es_preferencia_rapida(nota_redaccion):
        return []
    problemas = []
    terminos = (
        "hornear", "horno", "guisar", "guiso", "remojar", "remojo",
        "licuar", "freir profundo",
    )
    for numero_dia, dia in enumerate(menu.get("dias", []), start=1):
        if not isinstance(dia, dict):
            continue
        for comida in dia.get("comidas", []) or []:
            if not isinstance(comida, dict):
                continue
            pasos = comida.get("pasos")
            if not isinstance(pasos, list):
                continue
            if len(pasos) > 3:
                problemas.append(
                    f"dia {numero_dia}: la preferencia rapida pide maximo 3 "
                    f"pasos y {comida.get('nombre')} tiene {len(pasos)}")
            texto = normalizar_nombre(" ".join(
                paso for paso in pasos if isinstance(paso, str)))
            for termino in terminos:
                if re.search(
                        r"(?<![a-z0-9])" + re.escape(termino)
                        + r"(?![a-z0-9])", texto):
                    problemas.append(
                        f"dia {numero_dia}: la preferencia rapida no admite "
                        f"{termino}")
    return problemas


def validar_menu(menu: dict, canasta: dict, recetas_usadas: list,
                 dias: int | None = None, reparto: list | None = None,
                 nota_redaccion: str = "") -> dict:
    problemas = []
    if not isinstance(menu, dict) or not isinstance(menu.get("dias"), list):
        return {"valido": False, "problemas": ["menu sin dias"]}
    for inventado in _claves_no_permitidas(menu, CLAVES_MENU):
        problemas.append(f"menu: el modelo invento {inventado}")
    horizonte = dias if dias is not None else canasta.get("dias")
    if horizonte is not None and len(menu.get("dias", [])) != int(horizonte):
        problemas.append(
            f"el menu tiene {len(menu.get('dias', []))} dias y el plan pide "
            f"{horizonte}")
    disponibles = {a["nombre"]: a for a in canasta["alimentos"]}
    gramos_totales = {}
    costo_menu = 0.0
    nutrientes_menu = {}
    nombres_comidas = []
    abarrotes_totales = 0.0
    for numero_dia, dia in enumerate(menu.get("dias", []), start=1):
        if not isinstance(dia, dict) or not isinstance(
                dia.get("comidas"), list) or not dia.get("comidas"):
            problemas.append(f"dia {numero_dia} sin comidas")
            continue
        for inventado in _claves_no_permitidas(dia, CLAVES_DIA):
            problemas.append(
                f"dia {numero_dia}: el modelo invento {inventado}")
        for comida in dia.get("comidas", []):
            if not isinstance(comida, dict) or not isinstance(
                    comida.get("ingredientes"), dict):
                problemas.append(f"dia {numero_dia}: comida sin ingredientes")
                continue
            if isinstance(comida.get("nombre"), str):
                nombres_comidas.append(normalizar_nombre(comida["nombre"]))
            for inventado in _claves_no_permitidas(comida, CLAVES_COMIDA):
                problemas.append(
                    f"dia {numero_dia}: el modelo invento {inventado}")
            nombre_plato = comida.get("nombre")
            if (not isinstance(nombre_plato, str)
                    or not nombre_plato.strip()
                    or len(nombre_plato.strip()) > 120):
                problemas.append(
                    f"dia {numero_dia}: nombre de plato invalido")
            pasos = comida.get("pasos")
            if not (isinstance(pasos, list) and pasos
                    and len(pasos) <= MAX_PASOS_COMIDA
                    and all(isinstance(p, str) and p.strip()
                            and len(p.strip()) <= 240 for p in pasos)):
                problemas.append(
                    f"dia {numero_dia}: pasos de preparacion invalidos")
            ingredientes = comida["ingredientes"]
            for ingrediente, gramos in ingredientes.items():
                if (isinstance(gramos, bool)
                        or not isinstance(gramos, (int, float))
                        or not math.isfinite(gramos)
                        or gramos <= 0):
                    problemas.append(
                        f"gramo invalido para {ingrediente}: {gramos}")
                    continue
                if ingrediente in disponibles:
                    alimento = disponibles[ingrediente]
                    if gramos > alimento["gramos"] * (1 + MARGEN_TOLERANCIA) + 1:
                        problemas.append(
                            f"{ingrediente}: {gramos} g del menu exceden "
                            f"{alimento['gramos']} g de la canasta")
                        continue
                    gramos_totales[ingrediente] = (
                        gramos_totales.get(ingrediente, 0.0) + gramos)
                    costo_menu += gramos * alimento.get(
                        "precio_por_gramo", 0.0)
                    desperdicio = float(alimento.get("desperdicio") or 0.0)
                    for nutriente, valor in (alimento.get("nutrientes")
                                             or {}).items():
                        if valor:
                            nutrientes_menu[nutriente] = (
                                nutrientes_menu.get(nutriente, 0.0)
                                + float(valor) * (1.0 - desperdicio)
                                * gramos / 100.0)
                elif es_abarrote(ingrediente):
                    abarrotes_totales += gramos
                else:
                    problemas.append(
                        f"ingrediente fuera del solver y de la despensa: "
                        f"{ingrediente}")
    if abarrotes_totales > PESO_ABARROTE_MAX:
        problemas.append(
            f"abarrotes: {round(abarrotes_totales, 1)} g exceden "
            f"{PESO_ABARROTE_MAX} g en el menu")
    for alimento in canasta.get("alimentos", []):
        objetivo = float(alimento.get("gramos") or 0.0)
        usado = gramos_totales.get(alimento["nombre"], 0.0)
        piso = objetivo * (1 - MARGEN_TOLERANCIA) - 1
        techo = objetivo * (1 + MARGEN_TOLERANCIA) + 1
        if usado < piso:
            problemas.append(
                f"{alimento['nombre']}: el menu usa {usado} g y la canasta "
                f"asigna {objetivo} g")
        if usado > techo:
            problemas.append(
                f"{alimento['nombre']}: el menu usa {usado} g y excede "
                f"{objetivo} g de la canasta")
    if reparto:
        problemas.extend(_validar_reparto(menu, reparto))
    for receta in recetas_usadas:
        if not receta_usada(receta, nombres_comidas):
            continue
        for ingrediente in receta["ingredientes"]:
            if (ingrediente not in gramos_totales
                    and ingrediente not in disponibles
                    and not es_abarrote(ingrediente)):
                problemas.append(
                    f"receta usa ingrediente no solver: {ingrediente}")
    costo_recalculado = round(costo_menu, 2)
    limite_costo = canasta.get("costo_alimentos", 0.0) * (
        1 + MARGEN_TOLERANCIA) + 1
    if costo_recalculado > limite_costo:
        problemas.append(
            f"costo del menu {costo_recalculado} excede "
            f"{round(limite_costo, 2)} de la canasta")
    piso_costo = canasta.get("costo_alimentos", 0.0) * (
        1 - MARGEN_TOLERANCIA) - 1
    if costo_recalculado < piso_costo:
        problemas.append(
            f"costo del menu {costo_recalculado} no cubre "
            f"{round(piso_costo, 2)} de la canasta")
    for nutriente, valor_canasta in (canasta.get("nutrientes") or {}).items():
        valor_menu = round(nutrientes_menu.get(nutriente, 0.0), 2)
        if valor_menu > valor_canasta * (1 + MARGEN_TOLERANCIA) + 1:
            problemas.append(
                f"{nutriente}: el menu declara {valor_menu} y la canasta "
                f"aporta {valor_canasta}")
        if valor_menu < valor_canasta * (1 - MARGEN_TOLERANCIA) - 1:
            problemas.append(
                f"{nutriente}: el menu declara {valor_menu} y no cubre "
                f"{valor_canasta} de la canasta")
    problemas.extend(_problemas_coherencia(menu))
    problemas.extend(_problemas_mismo_plato(menu, nota_redaccion))
    problemas.extend(_problemas_preferencia_rapida(menu, nota_redaccion))
    if not problemas:
        return {
            "valido": True,
            "problemas": [],
            "costo_menu": costo_recalculado,
            "nutrientes_menu": {n: round(v, 2)
                                for n, v in nutrientes_menu.items()},
        }
    return {"valido": False, "problemas": problemas}
