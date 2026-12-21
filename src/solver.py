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


def construir_problema(alimentos, requerimientos, perfil, presupuesto,
                       alergias, cortes, grupos_proteina, grupos_verdura,
                       escala_hogar=1.0):
    pisos = PERFILES[perfil]
    problema = pulp.LpProblem("canasta_semanal", pulp.LpMinimize)
    x = {a["id"]: pulp.LpVariable(f"x_{a['id']}", lowBound=0) for a in alimentos}
    y = {a["id"]: pulp.LpVariable(f"y_{a['id']}", cat="Binary") for a in alimentos}

    problema += pulp.lpSum(a["precio_por_gramo"] * x[a["id"]] for a in alimentos)

    for a in alimentos:
        problema += x[a["id"]] >= a["m_gramos"] * escala_hogar * y[a["id"]]
        problema += x[a["id"]] <= a["M_gramos"] * escala_hogar * y[a["id"]]
        if a["id"] in alergias:
            problema += y[a["id"]] == 0

    for nutriente in NUTRIENTES:
        aporte = pulp.lpSum(
            a["nutrientes"][nutriente] * (1.0 - a["desperdicio"])
            * x[a["id"]] / 100.0
            for a in alimentos
        )
        piso = TOLERANCIA_BAJA * requerimientos[nutriente]
        if nutriente == "proteina":
            piso = pisos["proteina_piso"] * requerimientos[nutriente]
        problema += aporte >= piso
        problema += aporte <= TOLERANCIA_ALTA * requerimientos[nutriente]

    problema += pulp.lpSum(
        y[a["id"]] for a in alimentos if a["grupo"] in grupos_proteina
    ) >= pisos["proteinas_min"]
    problema += pulp.lpSum(
        y[a["id"]] for a in alimentos if a["grupo"] in grupos_verdura
    ) >= DIVERSIDAD_VERDURA_DEFAULT

    for corte in cortes:
        problema += pulp.lpSum(y[i] for i in corte) <= len(corte) - 1

    if presupuesto is not None:
        problema += pulp.lpSum(
            a["precio_por_gramo"] * x[a["id"]] for a in alimentos
        ) <= presupuesto

    return problema, x, y


def resolver(alimentos, requerimientos, perfil, presupuesto=None, alergias=(),
             cortes=(), margen_abarrote=0.0,
             grupos_proteina=GRUPOS_PROTEINA_DEFAULT,
             grupos_verdura=GRUPOS_VERDURA_DEFAULT, escala_hogar=1.0):
    solucion = resolver_con_presupuesto(
        alimentos, requerimientos, perfil, presupuesto, alergias,
        cortes, margen_abarrote, grupos_proteina, grupos_verdura, escala_hogar,
    )
    if solucion["estado"] == "optimo" or presupuesto is None:
        return solucion
    return resolver_con_presupuesto(
        alimentos, requerimientos, perfil, None, alergias,
        cortes, margen_abarrote, grupos_proteina, grupos_verdura, escala_hogar,
        rerun_sin_presupuesto=True,
    )


def resolver_con_presupuesto(alimentos, requerimientos, perfil, presupuesto,
                             alergias, cortes, margen_abarrote,
                             grupos_proteina, grupos_verdura, escala_hogar=1.0,
                             rerun_sin_presupuesto=False):
    problema, x, y = construir_problema(
        alimentos, requerimientos, perfil, presupuesto,
        alergias, cortes, grupos_proteina, grupos_verdura, escala_hogar,
    )
    problema.solve(pulp.HiGHS(msg=False))
    estado = pulp.LpStatus[problema.status]
    if estado != "Optimal":
        return {
            "estado": "infactible",
            "alimentos": [],
            "nutrientes": {},
            "margen_abarrote": margen_abarrote,
            "costo_total": None,
            "perfil": perfil,
        }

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
    resultado = {
        "estado": "optimo_sin_presupuesto" if rerun_sin_presupuesto else "optimo",
        "costo_alimentos": costo_alimentos,
        "alimentos": seleccion,
        "nutrientes": nutrientes,
        "margen_abarrote": round(margen_abarrote, 2),
        "costo_total": round(costo_alimentos + margen_abarrote, 2),
        "perfil": perfil,
    }
    return resultado
