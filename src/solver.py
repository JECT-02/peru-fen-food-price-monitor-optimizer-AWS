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
TOLERANCIA_BAJA = 0.90
TOLERANCIA_ALTA = 1.10
GRUPOS_PROTEINA_DEFAULT = ("Carnes y pescados", "Lacteos y huevos", "Legumbres")
GRUPOS_VERDURA_DEFAULT = ("Hortalizas",)
DIVERSIDAD_PROTEINA_DEFAULT = 2
DIVERSIDAD_VERDURA_DEFAULT = 3

PERFILES = {
    "ahorro": {"proteina_piso": TOLERANCIA_BAJA, "proteinas_min": 2},
    "balanceado": {"proteina_piso": 1.00, "proteinas_min": 2},
    "alta_proteina": {"proteina_piso": TOLERANCIA_ALTA, "proteinas_min": 3},
}

OBJETIVOS_MAX = {
    "max_proteina": "proteina",
    "max_hierro": "hierro",
    "max_calcio": "calcio",
    "max_vitamina_a": "vitamina_a",
    "max_vitamina_c": "vitamina_c",
}
OBJETIVOS_MIN = {"min_carbohidrato": "carbohidrato", "min_grasa": "grasa"}
OBJETIVOS = {"min_costo", *OBJETIVOS_MAX, *OBJETIVOS_MIN}

MGA_DELTA_DEFAULT = 0.10
MGA_K_DEFAULT = 3


def aporte_nutriente(alimentos, nutriente, x):
    return pulp.lpSum(
        a["nutrientes"][nutriente] * (1.0 - a["desperdicio"])
        * x[a["id"]] / 100.0
        for a in alimentos
    )


def construir_base(alimentos, requerimientos, perfil, presupuesto,
                   alergias, cortes, grupos_proteina, grupos_verdura,
                   escala_hogar=1.0, metas=None, pisos_minimos=None,
                   techos=None, tope_costo=None):
    if presupuesto is not None and tope_costo is not None:
        tope_costo = min(tope_costo, presupuesto)
    metas = metas or {}
    pisos_minimos = pisos_minimos or {}
    techos = techos or {}
    pisos = PERFILES[perfil]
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
            else:
                problema += aporte <= valor
        else:
            piso = TOLERANCIA_BAJA * requerimientos[nutriente]
            if nutriente == "proteina":
                piso = pisos["proteina_piso"] * requerimientos[nutriente]
            problema += aporte >= max(piso, piso_minimo)
            problema += aporte <= TOLERANCIA_ALTA * requerimientos[nutriente]

    problema += pulp.lpSum(
        y[a["id"]] for a in alimentos if a["grupo"] in grupos_proteina
    ) >= pisos["proteinas_min"]
    problema += pulp.lpSum(
        y[a["id"]] for a in alimentos if a["grupo"] in grupos_verdura
    ) >= DIVERSIDAD_VERDURA_DEFAULT

    for corte in cortes:
        problema += pulp.lpSum(y[i] for i in corte) <= len(corte) - 1

    costo = pulp.lpSum(a["precio_por_gramo"] * x[a["id"]] for a in alimentos)
    if presupuesto is not None:
        problema += costo <= presupuesto
    if tope_costo is not None:
        problema += costo <= tope_costo

    return problema, x, y, costo


def construir_problema(alimentos, requerimientos, perfil, presupuesto,
                       alergias, cortes, grupos_proteina, grupos_verdura,
                       escala_hogar=1.0, objetivo="min_costo", metas=None,
                       pisos_minimos=None, techos=None):
    if objetivo not in OBJETIVOS:
        raise ValueError("objetivo fuera de la lista blanca")
    if objetivo in OBJETIVOS_MAX and presupuesto is None:
        raise ValueError("el objetivo de maximizacion requiere presupuesto")
    problema, x, y, costo = construir_base(
        alimentos, requerimientos, perfil, presupuesto,
        alergias, cortes, grupos_proteina, grupos_verdura,
        escala_hogar, metas, pisos_minimos, techos,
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


def resolver(alimentos, requerimientos, perfil, presupuesto=None, alergias=(),
             cortes=(), margen_abarrote=0.0,
             grupos_proteina=GRUPOS_PROTEINA_DEFAULT,
             grupos_verdura=GRUPOS_VERDURA_DEFAULT, escala_hogar=1.0,
             objetivo="min_costo", metas=None, pisos_minimos=None, techos=None):
    if objetivo not in OBJETIVOS:
        return {"estado": "objetivo_invalido", "objetivo": objetivo,
                "alimentos": [], "nutrientes": {},
                "margen_abarrote": margen_abarrote, "costo_total": None,
                "perfil": perfil}
    if objetivo in OBJETIVOS_MAX and presupuesto is None:
        return {"estado": "objetivo_requiere_presupuesto",
                "objetivo": objetivo, "alimentos": [], "nutrientes": {},
                "margen_abarrote": margen_abarrote, "costo_total": None,
                "perfil": perfil}
    solucion = resolver_con_presupuesto(
        alimentos, requerimientos, perfil, presupuesto, alergias,
        cortes, margen_abarrote, grupos_proteina, grupos_verdura,
        escala_hogar, objetivo, metas, pisos_minimos, techos,
    )
    if solucion["estado"] == "optimo" or presupuesto is None:
        return solucion
    if objetivo in OBJETIVOS_MAX:
        return solucion
    return resolver_con_presupuesto(
        alimentos, requerimientos, perfil, None, alergias,
        cortes, margen_abarrote, grupos_proteina, grupos_verdura,
        escala_hogar, objetivo, metas, pisos_minimos, techos,
        rerun_sin_presupuesto=True,
    )


def resolver_con_presupuesto(alimentos, requerimientos, perfil, presupuesto,
                             alergias, cortes, margen_abarrote,
                             grupos_proteina, grupos_verdura,
                             escala_hogar=1.0, objetivo="min_costo",
                             metas=None, pisos_minimos=None, techos=None,
                             rerun_sin_presupuesto=False):
    problema, x, y = construir_problema(
        alimentos, requerimientos, perfil, presupuesto,
        alergias, cortes, grupos_proteina, grupos_verdura, escala_hogar,
        objetivo, metas, pisos_minimos, techos,
    )
    problema.solve(pulp.HiGHS(msg=False))
    estado = pulp.LpStatus[problema.status]
    if estado != "Optimal":
        return {
            "estado": "infactible",
            "objetivo": objetivo,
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
            seleccion.append({
                "id": a["id"],
                "nombre": a["nombre"],
                "grupo": a["grupo"],
                "gramos": gramos,
                "costo": round(gramos * a["precio_por_gramo"], 2),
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
                 cortes, margen_abarrote, grupos_proteina, grupos_verdura,
                 escala_hogar, metas, pisos_minimos, techos, base, paso,
                 previas, delta):
    tope = base["costo_alimentos"] * (1.0 + delta)
    problema, x, y, costo = construir_base(
        alimentos, requerimientos, perfil, presupuesto,
        alergias, [], grupos_proteina, grupos_verdura,
        escala_hogar, metas, pisos_minimos, techos, tope_costo=tope,
    )
    previos = [gramos_previos(solucion) for solucion in previas]
    usados = {a["id"] for previo in previos for a_id in previo}
    if paso == 1:
        problema.setObjective(pulp.lpSum(
            x[a["id"]] / a["M_gramos"] for a in alimentos if a["id"] in usados
        ))
    else:
        desviaciones = []
        for indice, previo in enumerate(previos):
            for a in alimentos:
                d_pos = pulp.LpVariable(f"dp_{paso}_{indice}_{a['id']}",
                                        lowBound=0)
                d_neg = pulp.LpVariable(f"dn_{paso}_{indice}_{a['id']}",
                                        lowBound=0)
                distancia = previo.get(a["id"], 0.0)
                problema += d_pos >= x[a["id"]] - distancia
                problema += d_neg >= distancia - x[a["id"]]
                desviaciones.append(d_pos + d_neg)
        problema.sense = pulp.LpMaximize
        problema.setObjective(pulp.lpSum(desviaciones))
    problema.solve(pulp.HiGHS(msg=False))
    estado = pulp.LpStatus[problema.status]
    if estado != "Optimal":
        return None
    return extraer_solucion(x, alimentos, "min_costo", margen_abarrote,
                            perfil, f"alternativa_{paso}")


def resolver_alternativas(alimentos, requerimientos, perfil, presupuesto=None,
                          alergias=(), cortes=(), margen_abarrote=0.0,
                          grupos_proteina=GRUPOS_PROTEINA_DEFAULT,
                          grupos_verdura=GRUPOS_VERDURA_DEFAULT,
                          escala_hogar=1.0, objetivo="min_costo", metas=None,
                          pisos_minimos=None, techos=None,
                          K=MGA_K_DEFAULT, delta=MGA_DELTA_DEFAULT):
    base = resolver(alimentos, requerimientos, perfil, presupuesto, alergias,
                    cortes, margen_abarrote, grupos_proteina, grupos_verdura,
                    escala_hogar, objetivo, metas, pisos_minimos, techos)
    if not str(base["estado"]).startswith("optimo") or K <= 1:
        return [base]
    previas = [base]
    alternativas = [base]
    for paso in range(1, K):
        alternativa = resolver_mga(
            alimentos, requerimientos, perfil, presupuesto, alergias,
            cortes, margen_abarrote, grupos_proteina, grupos_verdura,
            escala_hogar, metas, pisos_minimos, techos, base, paso, previas,
            delta,
        )
        if alternativa is None:
            break
        alternativas.append(alternativa)
        previas.append(alternativa)
    return alternativas
