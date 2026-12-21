import json

MARGEN_TOLERANCIA = 0.02


def validar_menu(menu: dict, canasta: dict, recetas_usadas: list) -> dict:
    problemas = []
    ingredientes_menu = {}
    for dia in menu.get("dias", []):
        for comida in dia.get("comidas", []):
            for ingrediente, gramos in comida.get("ingredientes", {}).items():
                ingredientes_menu[ingrediente] = (
                    ingredientes_menu.get(ingrediente, 0) + float(gramos)
                )
    disponibles = {a["nombre"]: a for a in canasta["alimentos"]}
    for ingrediente, gramos in ingredientes_menu.items():
        alimento = disponibles.get(ingrediente)
        if alimento is None:
            problemas.append(f"ingrediente fuera del solver: {ingrediente}")
            continue
        if gramos > alimento["gramos"] * (1 + MARGEN_TOLERANCIA) + 1:
            problemas.append(
                f"{ingrediente}: {gramos} g del menu exceden "
                f"{alimento['gramos']} g de la canasta"
            )
    for receta in recetas_usadas:
        for ingrediente in receta["ingredientes"]:
            if ingrediente not in ingredientes_menu and ingrediente not in disponibles:
                problemas.append(f"receta usa ingrediente no solver: {ingrediente}")
    if not problemas:
        return {"valido": True, "problemas": []}
    return {"valido": False, "problemas": problemas}
