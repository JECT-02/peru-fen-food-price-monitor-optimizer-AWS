import pulp

NUTRIENTES = (
    "kcal",
    "proteina",
    "grasa",
    "carbohidrato",
    "hierro",
    "calcio",
    "vitamina_a",
    "vitamina_c",
)
MICRONUTRIENTES = ("hierro", "calcio", "vitamina_a", "vitamina_c")
COBERTURA_MINIMA_MICRONUTRIENTES = 0.90
TOLERANCIA_BAJA = 0.90
TOLERANCIA_ALTA = 1.10
GRUPOS_PROTEINA_DEFAULT = ("Carnes y pescados", "Lacteos y huevos", "Legumbres")
GRUPOS_VERDURA_DEFAULT = ("Hortalizas",)
DIVERSIDAD_PROTEINA_DEFAULT = 2
DIVERSIDAD_VERDURA_DEFAULT = 3

PROTEINA_PISO = TOLERANCIA_BAJA
PROTEINAS_MIN = 2

OBJETIVOS_MAX = {
    "max_proteina": "proteina",
    "max_hierro": "hierro",
    "max_calcio": "calcio",
    "max_vitamina_a": "vitamina_a",
    "max_vitamina_c": "vitamina_c",
}
OBJETIVOS_MIN = {"min_carbohidrato": "carbohidrato",
                 "min_grasa": "grasa", "min_calorias": "kcal"}
OBJETIVOS = {"min_costo", *OBJETIVOS_MAX, *OBJETIVOS_MIN}

MGA_DELTA_DEFAULT = 0.10
MGA_K_DEFAULT = 3


def cargar_ranuras(ruta_ranuras=None):
    import json
    from pathlib import Path

    ruta = (Path(ruta_ranuras) if ruta_ranuras
            else Path(__file__).resolve().parents[1] / "data"
            / "grupos_intercambio.json")
    if not ruta.is_file():
        return []
    return json.loads(ruta.read_text(encoding="utf-8")).get("ranuras", [])


def ranuras_del_catalogo(ranuras: list, alimentos: list) -> tuple:
    disponibles = {a["id"]: a["nombre"] for a in alimentos}
    nombres = {nombre: pid for pid, nombre in disponibles.items()}
    efectivas = []
    sin_candidatos = []
    for ranura in ranuras:
        ids = [nombres[c] for c in ranura["candidatos"] if c in nombres]
        if ids:
            efectiva = dict(ranura)
            efectiva["ids"] = ids
            efectivas.append(efectiva)
        else:
            sin_candidatos.append(ranura["ranura"])
    return efectivas, sin_candidatos


def aporte_nutriente(alimentos, nutriente, x):
    return pulp.lpSum(
        a["nutrientes"][nutriente] * (1.0 - a["desperdicio"])
        * x[a["id"]] / 100.0
        for a in alimentos
    )


def construir_base(alimentos, requerimientos, perfil, presupuesto,
                   alergias, grupos_proteina, grupos_verdura,
                   escala_hogar=1.0, metas=None, pisos_minimos=None,
                   techos=None, tope_costo=None, ranuras=None,
                   bandas_seguras=None):
    if presupuesto is not None and tope_costo is not None:
        tope_costo = min(tope_costo, presupuesto)
    metas = metas or {}
    pisos_minimos = pisos_minimos or {}
    techos = techos or {}
    bandas_seguras = bandas_seguras or {}
    problema = pulp.LpProblem("canasta", pulp.LpMinimize)
    x = {a["id"]: pulp.LpVariable(f"x_{a['id']}", lowBound=0) for a in alimentos}
    y = {a["id"]: pulp.LpVariable(f"y_{a['id']}", cat="Binary") for a in alimentos}

    for a in alimentos:
        problema += x[a["id"]] >= a["m_gramos"] * escala_hogar * y[a["id"]]
        problema += x[a["id"]] <= a["M_gramos"] * escala_hogar * y[a["id"]]
        if a["id"] in alergias:
            problema += y[a["id"]] == 0

    for nutriente in NUTRIENTES:
        aporte = aporte_nutriente(alimentos, nutriente, x)
        piso_minimo = pisos_minimos.get(nutriente, 0.0)
        techo_config = techos.get(nutriente)
        if piso_minimo > 0:
            problema += aporte >= piso_minimo
        if techo_config is not None:
            problema += aporte <= techo_config
        if nutriente in metas:
            operador, valor = metas[nutriente]
            if operador == ">=":
                problema += aporte >= valor
                techo = techo_config
                if techo is None:
                    techo = max(TOLERANCIA_ALTA * requerimientos[nutriente],
                                valor)
                problema += aporte <= techo
            else:
                banda = bandas_seguras.get(nutriente)
                piso_banda = (banda[0] if banda
                              else TOLERANCIA_BAJA * requerimientos[nutriente])
                if (nutriente in ("carbohidrato", "grasa")
                        and piso_minimo > 0):
                    piso_banda = piso_minimo
                elif valor < piso_banda:
                    if piso_minimo > 0:
                        piso_banda = min(piso_minimo, valor)
                    else:
                        piso_banda = valor * TOLERANCIA_BAJA
                techo_banda = min(
                    valor, TOLERANCIA_ALTA * requerimientos[nutriente])
                if banda:
                    techo_banda = min(techo_banda, banda[1])
                problema += aporte <= techo_banda
                problema += aporte >= max(piso_banda, piso_minimo)
        else:
            banda = bandas_seguras.get(nutriente)
            if banda:
                piso, techo_banda = banda
            else:
                piso = TOLERANCIA_BAJA * requerimientos[nutriente]
                if nutriente == "proteina":
                    piso = PROTEINA_PISO * requerimientos[nutriente]
                techo_banda = TOLERANCIA_ALTA * requerimientos[nutriente]
            problema += aporte >= max(piso, piso_minimo)
            problema += aporte <= techo_banda

    problema += pulp.lpSum(
        y[a["id"]] for a in alimentos if a["grupo"] in grupos_proteina
    ) >= PROTEINAS_MIN
    problema += pulp.lpSum(
        y[a["id"]] for a in alimentos if a["grupo"] in grupos_verdura
    ) >= DIVERSIDAD_VERDURA_DEFAULT

    for ranura in ranuras or []:
        en_ranura = [a for a in alimentos if a["id"] in ranura["ids"]]
        suma = pulp.lpSum(x[a["id"]] for a in en_ranura)
        problema += suma >= ranura["min_g_semana"] * escala_hogar
        problema += suma <= ranura["max_g_semana"] * escala_hogar
        maximo_distintos = ranura.get("max_distintos")
        if maximo_distintos is not None:
            problema += pulp.lpSum(
                y[a["id"]] for a in en_ranura
            ) <= int(maximo_distintos)
        minimo_individual = float(
            ranura.get("min_individual_g_semana") or 0.0)
        for a in en_ranura:
            problema += x[a["id"]] <= (
                ranura["max_individual_g"] * escala_hogar * y[a["id"]])
            if minimo_individual > 0:
                problema += x[a["id"]] >= (
                    minimo_individual * escala_hogar * y[a["id"]])

    costo = pulp.lpSum(a["precio_por_gramo"] * x[a["id"]] for a in alimentos)
    if presupuesto is not None:
        problema += costo <= presupuesto
    if tope_costo is not None:
        problema += costo <= tope_costo

    return problema, x, y, costo


def construir_problema(alimentos, requerimientos, perfil, presupuesto,
                       alergias, grupos_proteina, grupos_verdura,
                       escala_hogar=1.0, objetivo="min_costo", metas=None,
                       pisos_minimos=None, techos=None, ranuras=None,
                       bandas_seguras=None):
    if objetivo not in OBJETIVOS:
        raise ValueError("objetivo fuera de la lista blanca")
    if objetivo in OBJETIVOS_MAX and presupuesto is None:
        raise ValueError("el objetivo de maximizacion requiere presupuesto")
    problema, x, y, costo = construir_base(
        alimentos, requerimientos, perfil, presupuesto,
        alergias, grupos_proteina, grupos_verdura,
        escala_hogar, metas, pisos_minimos, techos, ranuras=ranuras,
        bandas_seguras=bandas_seguras,
    )
    problema.sense = (pulp.LpMaximize if objetivo in OBJETIVOS_MAX
                      else pulp.LpMinimize)
    if objetivo in OBJETIVOS_MAX:
        problema.setObjective(aporte_nutriente(alimentos, OBJETIVOS_MAX[objetivo], x))
    elif objetivo in OBJETIVOS_MIN:
        problema.setObjective(aporte_nutriente(alimentos, OBJETIVOS_MIN[objetivo], x))
    else:
        problema.setObjective(costo)
    return problema, x, y


_CONFIG_SEGURIDAD = None


def _config_seguridad() -> dict:
    global _CONFIG_SEGURIDAD
    if _CONFIG_SEGURIDAD is None:
        from src.requerimientos import cargar_configuracion
        _CONFIG_SEGURIDAD = cargar_configuracion()
    return _CONFIG_SEGURIDAD


def _escalar_ranuras(ranuras, requerimientos: dict,
                     escala_hogar: float, alimentos: list):
    if not ranuras:
        return ranuras
    kcal = requerimientos.get("kcal")
    if not kcal:
        return ranuras
    config = _config_seguridad()
    referencia = (float(config["kcal_referencia_ranuras"])
                  * 7.0 * escala_hogar)
    factor_energia = (min(1.0, float(kcal) / referencia)
                      if referencia else 1.0)
    factor_minimo = factor_energia
    proteina = requerimientos.get("proteina")
    if proteina and alimentos:
        por_id = {a["id"]: a for a in alimentos}
        proteina_slots = 0.0
        for ranura in ranuras:
            proteinas = [
                por_id[i]["nutrientes"]["proteina"] * ranura["min_g_semana"]
                / 100.0 for i in ranura["ids"] if i in por_id
            ]
            if proteinas:
                proteina_slots += min(proteinas)
        proteina_slots_horizonte = proteina_slots * escala_hogar
        if (proteina_slots_horizonte > 0
                and proteina_slots_horizonte * factor_energia
                > float(proteina)):
            fraccion = float(config.get("fraccion_proteina_ranuras", 0.25))
            factor_minimo = min(
                factor_energia,
                max(0.0, float(proteina) * fraccion
                    / proteina_slots_horizonte))
    return [{
        **ranura,
        "min_g_semana": ranura["min_g_semana"] * factor_minimo,
        "max_g_semana": ranura["max_g_semana"] * factor_energia,
        "max_individual_g": ranura["max_individual_g"] * factor_energia,
        "min_individual_g_semana": float(
            ranura.get("min_individual_g_semana") or 0.0) * factor_minimo,
    } for ranura in ranuras]


def resolver(alimentos, requerimientos, perfil, presupuesto=None, alergias=(),
             margen_abarrote=0.0,
             grupos_proteina=GRUPOS_PROTEINA_DEFAULT,
             grupos_verdura=GRUPOS_VERDURA_DEFAULT, escala_hogar=1.0,
             objetivo="min_costo", metas=None, pisos_minimos=None, techos=None,
             ranuras=None, bandas_seguras=None):
    if objetivo not in OBJETIVOS:
        return {"estado": "objetivo_invalido", "objetivo": objetivo,
                "base_peso": "crudo",
                "alimentos": [], "nutrientes": {},
                "margen_abarrote": margen_abarrote, "costo_total": None,
                "perfil": perfil}
    if objetivo in OBJETIVOS_MAX and presupuesto is None:
        return {"estado": "objetivo_requiere_presupuesto",
                "objetivo": objetivo, "base_peso": "crudo",
                "alimentos": [], "nutrientes": {},
                "margen_abarrote": margen_abarrote, "costo_total": None,
                "perfil": perfil}
    ranuras_efectivas = _escalar_ranuras(
        ranuras, requerimientos, escala_hogar, alimentos)

    def correr(bandas, ranuras_actuales):
        solucion = resolver_con_presupuesto(
            alimentos, requerimientos, perfil, presupuesto, alergias,
            margen_abarrote, grupos_proteina, grupos_verdura,
            escala_hogar, objetivo, metas, pisos_minimos, techos,
            ranuras_actuales, bandas_seguras=bandas,
        )
        if (solucion["estado"] != "infactible"
                or presupuesto is None or objetivo in OBJETIVOS_MAX):
            return solucion
        return resolver_con_presupuesto(
            alimentos, requerimientos, perfil, None, alergias,
            margen_abarrote, grupos_proteina, grupos_verdura,
            escala_hogar, objetivo, metas, pisos_minimos, techos,
            ranuras_actuales, rerun_sin_presupuesto=True,
            bandas_seguras=bandas,
        )

    return correr(bandas_seguras, ranuras_efectivas)


def resolver_con_presupuesto(alimentos, requerimientos, perfil, presupuesto,
                             alergias, margen_abarrote,
                             grupos_proteina, grupos_verdura,
                             escala_hogar=1.0, objetivo="min_costo",
                             metas=None, pisos_minimos=None, techos=None,
                             ranuras=None, rerun_sin_presupuesto=False,
                             bandas_seguras=None):
    problema, x, y = construir_problema(
        alimentos, requerimientos, perfil, presupuesto,
        alergias, grupos_proteina, grupos_verdura, escala_hogar,
        objetivo, metas, pisos_minimos, techos, ranuras,
        bandas_seguras=bandas_seguras,
    )
    problema.solve(pulp.HiGHS(msg=False))
    estado = pulp.LpStatus[problema.status]
    if estado != "Optimal":
        return {
            "estado": "infactible",
            "objetivo": objetivo,
            "base_peso": "crudo",
            "alimentos": [],
            "nutrientes": {},
            "margen_abarrote": margen_abarrote,
            "costo_total": None,
            "perfil": perfil,
        }
    return extraer_solucion(x, alimentos, objetivo, margen_abarrote, perfil,
                            "optimo_sin_presupuesto" if rerun_sin_presupuesto
                            else "optimo")


def extraer_solucion(x, alimentos, objetivo, margen_abarrote, perfil,
                     estado):
    seleccion = []
    for a in alimentos:
        gramos = round(x[a["id"]].value() or 0.0, 1)
        if gramos > 0:
            kcal_por_100g = a["nutrientes"].get("kcal") or 0.0
            seleccion.append({
                "id": a["id"],
                "nombre": a["nombre"],
                "grupo": a["grupo"],
                "gramos": gramos,
                "costo": round(gramos * a["precio_por_gramo"], 2),
                "precio_por_gramo": a["precio_por_gramo"],
                "precio_kg": a.get("precio_kg"),
                "fuente": a.get("fuente") or "",
                "nutrientes": a["nutrientes"],
                "desperdicio": a["desperdicio"],
                "kcal_aporte": round(kcal_por_100g * (1.0 - a["desperdicio"])
                                     * gramos / 100.0, 1),
                "fecha_precio": a.get("fecha_precio"),
                "edad_precio": a.get("edad_precio"),
            })

    nutrientes = {}
    for nutriente in NUTRIENTES:
        nutrientes[nutriente] = round(sum(
            a["nutrientes"][nutriente] * (1.0 - a["desperdicio"])
            * (x[a["id"]].value() or 0.0) / 100.0
            for a in alimentos
        ), 2)

    costo_alimentos = round(sum(s["costo"] for s in seleccion), 2)
    return {
        "estado": estado,
        "objetivo": objetivo,
        "base_peso": "crudo",
        "costo_alimentos": costo_alimentos,
        "alimentos": seleccion,
        "nutrientes": nutrientes,
        "margen_abarrote": round(margen_abarrote, 2),
        "costo_total": round(costo_alimentos + margen_abarrote, 2),
        "perfil": perfil,
    }


def gramos_previos(solucion: dict) -> dict:
    return {a["id"]: a["gramos"] for a in solucion["alimentos"]}


def resolver_mga(alimentos, requerimientos, perfil, presupuesto, alergias,
                 margen_abarrote, grupos_proteina, grupos_verdura,
                 escala_hogar, metas, pisos_minimos, techos, ranuras,
                 base, paso, previas, delta, objetivo="min_costo",
                 bandas_seguras=None):
    tope = base["costo_alimentos"] * (1.0 + delta)
    problema, x, y, costo = construir_base(
        alimentos, requerimientos, perfil, presupuesto,
        alergias, grupos_proteina, grupos_verdura,
        escala_hogar, metas, pisos_minimos, techos, tope_costo=tope,
        ranuras=ranuras, bandas_seguras=bandas_seguras,
    )
    previos = [gramos_previos(solucion) for solucion in previas]
    usados = {a_id for previo in previos for a_id in previo}
    if paso % 2 == 1:
        problema.setObjective(pulp.lpSum(
            x[a["id"]] / a["M_gramos"] for a in alimentos if a["id"] in usados
        ))
    else:
        problema.sense = pulp.LpMaximize
        problema.setObjective(costo)
    problema.solve(pulp.HiGHS(msg=False))
    estado = pulp.LpStatus[problema.status]
    if estado != "Optimal":
        return None
    return extraer_solucion(x, alimentos, objetivo, margen_abarrote,
                            perfil, f"alternativa_{paso}")


def cobertura_micronutrientes(solucion: dict,
                              requerimientos: dict) -> dict:
    cobertura = {}
    for nutriente in MICRONUTRIENTES:
        requerido = float(requerimientos.get(nutriente) or 0.0)
        if requerido <= 0:
            continue
        aporte = float(
            (solucion.get("nutrientes") or {}).get(nutriente) or 0.0)
        cobertura[nutriente] = round(aporte / requerido, 4)
    return cobertura


def anotar_cobertura_micronutrientes(solucion: dict,
                                     requerimientos: dict) -> dict:
    cobertura = cobertura_micronutrientes(solucion, requerimientos)
    solucion["cobertura_micronutrientes"] = cobertura
    solucion["nutrientes_relajados"] = [
        nutriente for nutriente, ratio in cobertura.items()
        if ratio < COBERTURA_MINIMA_MICRONUTRIENTES - 0.001
    ]
    return solucion


def _bandas_micro_relajadas(bandas_seguras, techos, requerimientos,
                            nivel_cobertura):
    bandas = dict(bandas_seguras or {})
    for nutriente in MICRONUTRIENTES:
        requerido = float(requerimientos.get(nutriente) or 0.0)
        if requerido <= 0:
            continue
        banda_actual = bandas.get(nutriente)
        techo = (banda_actual[1] if banda_actual
                 else (techos or {}).get(nutriente))
        if techo is None:
            techo = max(1e12, requerido * 100.0)
        piso_original = float(banda_actual[0]) if banda_actual else 0.0
        piso_relajado = float(nivel_cobertura) * requerido * 0.999
        bandas[nutriente] = (
            max(0.0, min(piso_original, piso_relajado)), techo)
    return bandas


def _resolver_relajando_micronutrientes(
        alimentos, requerimientos, perfil, presupuesto, alergias,
        margen_abarrote, grupos_proteina, grupos_verdura, escala_hogar,
        objetivo, metas, pisos_minimos, techos, ranuras, bandas_seguras):
    bandas_busqueda = dict(bandas_seguras or {})
    for nutriente in MICRONUTRIENTES:
        banda_actual = bandas_busqueda.get(nutriente)
        techo = (banda_actual[1] if banda_actual
                 else (techos or {}).get(nutriente))
        requerido = float(requerimientos.get(nutriente) or 0.0)
        if techo is None:
            techo = max(1e12, requerido * 100.0)
        bandas_busqueda[nutriente] = (0.0, techo)
    problema, x, y, costo = construir_base(
        alimentos, requerimientos, perfil, presupuesto, alergias,
        grupos_proteina, grupos_verdura, escala_hogar, metas,
        pisos_minimos, techos, ranuras=ranuras,
        bandas_seguras=bandas_busqueda)
    cobertura_minima = pulp.LpVariable("cobertura_minima", lowBound=0)
    for nutriente in MICRONUTRIENTES:
        requerido = float(requerimientos.get(nutriente) or 0.0)
        if requerido <= 0:
            continue
        problema += (aporte_nutriente(alimentos, nutriente, x)
                     >= cobertura_minima * requerido)
    problema.sense = pulp.LpMaximize
    problema.setObjective(cobertura_minima)
    problema.solve(pulp.HiGHS(msg=False))
    if pulp.LpStatus[problema.status] != "Optimal":
        return None
    nivel = float(cobertura_minima.value() or 0.0)
    if nivel <= 0.0:
        return None
    bandas_relajadas = _bandas_micro_relajadas(
        bandas_seguras, techos, requerimientos, nivel)
    solucion = resolver(
        alimentos, requerimientos, perfil, presupuesto, alergias,
        margen_abarrote, grupos_proteina, grupos_verdura, escala_hogar,
        objetivo, metas, pisos_minimos, techos, ranuras,
        bandas_seguras=bandas_relajadas)
    if not str(solucion["estado"]).startswith("optimo"):
        return None
    return solucion, bandas_relajadas


def resolver_alternativas(alimentos, requerimientos, perfil, presupuesto=None,
                          alergias=(), margen_abarrote=0.0,
                          grupos_proteina=GRUPOS_PROTEINA_DEFAULT,
                          grupos_verdura=GRUPOS_VERDURA_DEFAULT,
                          escala_hogar=1.0, objetivo="min_costo", metas=None,
                          pisos_minimos=None, techos=None, ranuras=None,
                          K=MGA_K_DEFAULT, delta=MGA_DELTA_DEFAULT,
                          bandas_seguras=None):
    ranuras_efectivas = _escalar_ranuras(
        ranuras, requerimientos, escala_hogar, alimentos)
    bandas_efectivas = bandas_seguras
    base = resolver(alimentos, requerimientos, perfil, presupuesto, alergias,
                    margen_abarrote, grupos_proteina, grupos_verdura,
                    escala_hogar, objetivo, metas, pisos_minimos, techos,
                    ranuras, bandas_seguras=bandas_efectivas)
    relajada = False
    if base["estado"] == "infactible":
        resultado = _resolver_relajando_micronutrientes(
            alimentos, requerimientos, perfil, presupuesto, alergias,
            margen_abarrote, grupos_proteina, grupos_verdura, escala_hogar,
            objetivo, metas, pisos_minimos, techos, ranuras_efectivas,
            bandas_efectivas)
        if resultado is not None:
            base, bandas_efectivas = resultado
            relajada = True
    if not str(base["estado"]).startswith("optimo") or K <= 1:
        if relajada:
            anotar_cobertura_micronutrientes(base, requerimientos)
        return [base]
    previas = [base]
    alternativas = [base]
    for paso in range(1, K):
        alternativa = resolver_mga(
            alimentos, requerimientos, perfil, presupuesto, alergias,
            margen_abarrote, grupos_proteina, grupos_verdura,
            escala_hogar, metas, pisos_minimos, techos, ranuras_efectivas,
            base, paso, previas, delta, objetivo,
            bandas_seguras=bandas_efectivas,
        )
        if alternativa is None:
            break
        alternativas.append(alternativa)
        previas.append(alternativa)
    if relajada:
        for alternativa in alternativas:
            anotar_cobertura_micronutrientes(alternativa, requerimientos)
    return alternativas
