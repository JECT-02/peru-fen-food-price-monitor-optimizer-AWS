import math

from src.requerimientos import (
    KCAL_POR_GRASA,
    cargar_configuracion,
    requerimientos_persona,
)
from src.solver import OBJETIVOS, OBJETIVOS_MAX, OBJETIVOS_MIN

ACTIVIDADES = ("sedentario", "ligero", "moderado", "alto")
SEXOS = ("varon", "mujer")
ALIAS_SEXO = {
    "hombre": "varon", "varon": "varon", "varón": "varon",
    "masculino": "varon", "mujer": "mujer", "femenino": "mujer",
}
ALIAS_ACTIVIDAD = {
    "sedentario": "sedentario", "sedentaria": "sedentario",
    "ligero": "ligero", "ligera": "ligero",
    "moderado": "moderado", "moderada": "moderado",
    "alto": "alto", "alta": "alto",
}
OPERADORES = (">=", "<=")
BASES = ("g_por_kg_peso", "absoluto")
META_NUTRIENTES = ("kcal", "proteina", "grasa", "carbohidrato", "hierro",
                   "calcio", "vitamina_a", "vitamina_c")
RANGOS_PERSONA = {
    "edad": (1, 100),
    "peso_kg": (5.0, 250.0),
    "estatura_cm": (60.0, 230.0),
}
DIAS_RANGO = (1, 14)


def rechazo(estado: str, motivo: str) -> dict:
    return {"estado": estado, "motivo": motivo}


def _normalizar_alias(valor, alias: dict):
    if not isinstance(valor, str):
        return valor
    return alias.get(valor.strip().lower(), valor)


def revisar_persona(persona: dict) -> dict | None:
    for campo, (minimo, maximo) in RANGOS_PERSONA.items():
        if campo not in persona:
            return rechazo("invalido", f"persona sin {campo}")
        crudo = persona[campo]
        if isinstance(crudo, bool):
            return rechazo("invalido", f"{campo} no numerico")
        try:
            valor = float(crudo)
        except (TypeError, ValueError):
            return rechazo("invalido", f"{campo} no numerico")
        if valor != valor or valor in (float("inf"), float("-inf")):
            return rechazo("invalido", f"{campo} fuera de rango")
        if campo == "edad" and not valor.is_integer():
            return rechazo("invalido", "edad debe ser entero")
        if valor < minimo or valor > maximo:
            return rechazo(
                "invalido",
                f"{campo} fuera del rango plausible {minimo}-{maximo}")
    if _normalizar_alias(persona.get("sexo"), ALIAS_SEXO) not in SEXOS:
        return rechazo("invalido", "sexo fuera de la lista permitida")
    if _normalizar_alias(persona.get("actividad"),
                         ALIAS_ACTIVIDAD) not in ACTIVIDADES:
        return rechazo("invalido", "actividad fuera de la lista permitida")
    return None


def normalizar_objetivos(objetivo_bruto) -> tuple:
    if objetivo_bruto is None:
        return ["min_costo"], None
    if not isinstance(objetivo_bruto, dict):
        return None, "objetivo invalido"
    if "tipo" in objetivo_bruto and not isinstance(
            objetivo_bruto.get("tipo"), str):
        return None, "objetivo invalido"
    tipo = objetivo_bruto.get("tipo")
    if tipo is not None and tipo not in OBJETIVOS:
        return None, "objetivo fuera de la lista blanca"
    tipos = objetivo_bruto.get("tipos")
    if tipos is None:
        tipos = [tipo] if tipo is not None else ["min_costo"]
    elif (not isinstance(tipos, list) or not tipos
          or any(not isinstance(t, str) for t in tipos)):
        return None, "objetivo invalido"
    for item in tipos:
        if item not in OBJETIVOS:
            return None, "objetivo fuera de la lista blanca"
    return list(dict.fromkeys(tipos)), None


def meta_normalizada(nutriente: str, operador: str, valor_dia: float) -> dict:
    return {"nutriente": nutriente, "operador": operador,
            "valor_dia": round(valor_dia, 2)}


def clamps_de_meta(nutriente: str, operador: str, valor_dia: float,
                   persona: dict, requerimientos: dict, config: dict) -> tuple:
    clamps = []
    if nutriente == "proteina":
        minimo = config["proteina_meta_g_por_kg_min"] * persona["peso_kg"]
        maximo = config["proteina_meta_g_por_kg_max"] * persona["peso_kg"]
        if operador == ">=":
            if valor_dia < minimo:
                valor_dia, clamps = minimo, [
                    "proteina elevada al basal 0.8 g/kg"]
            elif valor_dia > maximo:
                valor_dia, clamps = maximo, [
                    "proteina limitada al techo 2.2 g/kg"]
        elif valor_dia < minimo:
            valor_dia, clamps = minimo, [
                "proteina elevada al basal 0.8 g/kg"]
        elif valor_dia > maximo:
            valor_dia, clamps = maximo, [
                "proteina limitada al techo 2.2 g/kg"]
    elif nutriente == "kcal" and operador == "<=":
        piso = requerimientos["kcal"] * (1.0 - config["deficit_maximo_pct"])
        if valor_dia < piso:
            valor_dia, clamps = piso, ["deficit kcal limitado al maximo permitido"]
    elif nutriente == "kcal" and operador == ">=":
        techo = requerimientos["kcal"] * (1.0 + config["superavit_maximo_pct"])
        if valor_dia > techo:
            valor_dia, clamps = techo, ["superavit kcal limitado al maximo permitido"]
    elif nutriente in config["limites_superiores"] and operador == ">=":
        techo = config["limites_superiores"][nutriente]
        if valor_dia > techo:
            valor_dia, clamps = techo, [f"{nutriente} limitado al techo de seguridad"]
    elif nutriente == "carbohidrato" and operador == "<=":
        piso = config["carbohidrato_piso_g_dia"]
        if valor_dia < piso:
            valor_dia, clamps = piso, ["carbohidratos limitados al piso de seguridad"]
    elif nutriente == "grasa" and operador == "<=":
        piso = config["grasa_pct_energia_min"] * requerimientos["kcal"] / KCAL_POR_GRASA
        if valor_dia < piso:
            valor_dia, clamps = piso, ["grasa limitada al piso de seguridad"]
    elif nutriente == "grasa" and operador == ">=":
        techo = (config.get("grasa_pct_energia_max", 0.35)
                 * requerimientos["kcal"] / KCAL_POR_GRASA)
        if valor_dia > techo:
            valor_dia, clamps = techo, ["grasa limitada al techo de seguridad"]
    return meta_normalizada(nutriente, operador, valor_dia), clamps


def operadores_de_objetivos(objetivos: list) -> dict:
    operadores = {}
    for objetivo in objetivos:
        if objetivo in OBJETIVOS_MAX:
            operadores[OBJETIVOS_MAX[objetivo]] = ">="
        elif objetivo in OBJETIVOS_MIN:
            operadores[OBJETIVOS_MIN[objetivo]] = "<="
    return operadores


def validar_metas(cuerpo: dict, objetivos: list, persona: dict,
                  requerimientos: dict, config: dict) -> dict | str:
    metas_brutas = cuerpo.get("metas")
    if metas_brutas is None:
        metas_brutas = []
    if not isinstance(metas_brutas, list):
        return "metas debe ser una lista"
    operadores = operadores_de_objetivos(objetivos)
    permite_cualquier_meta = "min_costo" in objetivos
    metas = {}
    clamps = []
    for bruta in metas_brutas:
        if not isinstance(bruta, dict):
            return "cada meta debe ser un objeto"
        nutriente = bruta.get("nutriente")
        operador = bruta.get("operador")
        valor = bruta.get("valor")
        base = bruta.get("base", "absoluto")
        if not isinstance(nutriente, str) or nutriente not in META_NUTRIENTES:
            return f"meta sobre nutriente fuera de lista: {nutriente}"
        if not isinstance(operador, str) or operador not in OPERADORES:
            return "operador fuera de la lista permitida"
        if not isinstance(base, str) or base not in BASES:
            return "base fuera de la lista permitida"
        if base == "g_por_kg_peso" and nutriente != "proteina":
            return "base g_por_kg_peso solo aplica a proteina"
        if isinstance(valor, bool):
            return "valor de meta no numerico"
        try:
            valor = float(valor)
        except (TypeError, ValueError):
            return "valor de meta no numerico"
        if not math.isfinite(valor):
            return "valor de meta fuera de rango"
        if valor <= 0:
            return "valor de meta debe ser positivo"
        if not permite_cualquier_meta and nutriente not in operadores:
            return "las metas de este objetivo aplican solo a su nutriente"
        if nutriente in operadores and operador != operadores[nutriente]:
            return "operador inconsistente con el objetivo"
        if nutriente in metas:
            return f"meta duplicada para {nutriente}"
        valor_dia = (valor * persona["peso_kg"]
                     if base == "g_por_kg_peso" else valor)
        normalizada, nuevos = clamps_de_meta(
            nutriente, operador, valor_dia, persona, requerimientos, config)
        metas[nutriente] = normalizada
        clamps.extend(nuevos)
    for nutriente, operador in operadores.items():
        if nutriente in metas:
            continue
        if nutriente == "proteina" and operador == ">=":
            valor_dia = config.get(
                "proteina_meta_sugerida_g_por_kg", 2.0) * persona["peso_kg"]
        elif nutriente == "kcal" and operador == "<=":
            deficit = config.get("deficit_calorias_pct_default", 0.10)
            valor_dia = requerimientos["kcal"] * (1.0 - deficit)
        else:
            valor_dia = requerimientos[nutriente]
        normalizada, nuevos = clamps_de_meta(
            nutriente, operador, valor_dia, persona, requerimientos, config)
        metas[nutriente] = normalizada
        clamps.extend(nuevos)
    return {"metas": metas, "clamps": clamps}


def validar(cuerpo: dict) -> dict:
    config = cargar_configuracion()
    persona = cuerpo.get("persona")
    if not isinstance(persona, dict):
        return rechazo("invalido", "persona requerida")
    revision = revisar_persona(persona)
    if revision:
        return revision
    objetivos, motivo = normalizar_objetivos(cuerpo.get("objetivo"))
    if motivo:
        return rechazo("invalido", motivo)
    persona_normalizada = {
        "edad": int(persona["edad"]),
        "sexo": _normalizar_alias(persona["sexo"], ALIAS_SEXO),
        "peso_kg": float(persona["peso_kg"]),
        "estatura_cm": float(persona["estatura_cm"]),
        "actividad": _normalizar_alias(persona["actividad"],
                                       ALIAS_ACTIVIDAD),
    }
    if "min_calorias" in objetivos and persona_normalizada["edad"] < 18:
        return rechazo("invalido", "deficit calorico solo para adultos")
    try:
        requerimientos = requerimientos_persona(persona_normalizada)
    except (KeyError, TypeError, ValueError):
        return rechazo("invalido", "persona no procesable")
    revision = validar_metas(
        cuerpo, objetivos, persona_normalizada, requerimientos, config)
    if isinstance(revision, str):
        return rechazo("invalido", revision)
    dias = cuerpo.get("dias", 7)
    if isinstance(dias, bool):
        return rechazo("invalido", "dias no numericos")
    try:
        dias_num = float(dias)
    except (TypeError, ValueError):
        return rechazo("invalido", "dias no numericos")
    if not math.isfinite(dias_num) or not dias_num.is_integer():
        return rechazo("invalido", "dias debe ser entero")
    dias = int(dias_num)
    if dias < DIAS_RANGO[0] or dias > DIAS_RANGO[1]:
        return rechazo("invalido", "dias fuera del rango permitido")
    alergias_brutas = cuerpo.get("alergias")
    exclusiones_brutas = cuerpo.get("exclusiones")
    if alergias_brutas is None:
        alergias_brutas = []
    if exclusiones_brutas is None:
        exclusiones_brutas = []
    if not isinstance(alergias_brutas, list):
        return rechazo("invalido", "alergias debe ser una lista")
    if not isinstance(exclusiones_brutas, list):
        return rechazo("invalido", "exclusiones debe ser una lista")
    alergias = sorted({str(a).strip() for a in alergias_brutas
                       if str(a).strip()})
    exclusiones = sorted({str(e).strip() for e in exclusiones_brutas
                          if str(e).strip()})
    return {
        "estado": "valido",
        "persona": persona_normalizada,
        "objetivo": objetivos[0],
        "objetivo_solver": "min_costo",
        "objetivos": objetivos,
        "metas": revision["metas"],
        "requerimientos": requerimientos,
        "alergias": alergias,
        "exclusiones": exclusiones,
        "dias": dias,
        "clamps": revision["clamps"],
    }
