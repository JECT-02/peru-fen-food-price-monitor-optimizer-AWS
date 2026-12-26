MARGEN_TOLERANCIA = 0.02
PESO_ABARROTE_MAX = 100

ABARROTES = (
    "sal", "pimienta", "comino", "oregano", "orégano", "vinagre",
    "especias", "hierbas", "palillo", "canela", "curry", "ajo en polvo",
    "merquen", "mostaza", "caldo", "cubitos",
)


def es_abarrote(nombre: str) -> bool:
    return any(termino in nombre.lower() for termino in ABARROTES)


def validar_menu(menu: dict, canasta: dict, recetas_usadas: list) -> dict:
    problemas = []
    if not isinstance(menu, dict) or not isinstance(menu.get("dias"), list):
        return {"valido": False, "problemas": ["menu sin dias"]}
    disponibles = {a["nombre"]: a for a in canasta["alimentos"]}
    gramos_totales = {}
    costo_menu = 0.0
    nutrientes_menu = {}
    for numero_dia, dia in enumerate(menu.get("dias", []), start=1):
        if not isinstance(dia, dict) or not isinstance(
                dia.get("comidas"), list) or not dia.get("comidas"):
            problemas.append(f"dia {numero_dia} sin comidas")
            continue
        for comida in dia.get("comidas", []):
            if not isinstance(comida, dict) or not isinstance(
                    comida.get("ingredientes"), dict):
                problemas.append(f"dia {numero_dia}: comida sin ingredientes")
                continue
            for inventado in ("costo", "nutrientes", "kcal", "nutricion"):
                if inventado in comida:
                    problemas.append(
                        f"dia {numero_dia}: el modelo invento {inventado}")
            ingredientes = comida["ingredientes"]
            for ingrediente, gramos in ingredientes.items():
                if not isinstance(gramos, (int, float)) or gramos <= 0:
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
                    for nutriente, valor in (alimento.get("nutrientes")
                                             or {}).items():
                        if valor:
                            nutrientes_menu[nutriente] = (
                                nutrientes_menu.get(nutriente, 0.0)
                                + float(valor) * gramos / 100.0)
                elif es_abarrote(ingrediente):
                    if gramos > PESO_ABARROTE_MAX:
                        problemas.append(
                            f"abarrote {ingrediente}: {gramos} g exceden "
                            f"{PESO_ABARROTE_MAX} g")
                else:
                    problemas.append(
                        f"ingrediente fuera del solver y de la despensa: "
                        f"{ingrediente}")
    for receta in recetas_usadas:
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
    for nutriente, valor_canasta in (canasta.get("nutrientes") or {}).items():
        valor_menu = round(nutrientes_menu.get(nutriente, 0.0), 2)
        if valor_menu > valor_canasta * (1 + MARGEN_TOLERANCIA) + 1:
            problemas.append(
                f"{nutriente}: el menu declara {valor_menu} y la canasta "
                f"aporta {valor_canasta}")
    if not problemas:
        return {
            "valido": True,
            "problemas": [],
            "costo_menu": costo_recalculado,
            "nutrientes_menu": {n: round(v, 2)
                                for n, v in nutrientes_menu.items()},
        }
    return {"valido": False, "problemas": problemas}
