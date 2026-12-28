import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CATALOGO_RUTA = RAIZ / "data" / "catalogo_nutricional.json"
CONFIG_RUTA = RAIZ / "data" / "seguridad_config.json"

FACTORES_ACTIVIDAD = {
    "sedentario": 1.2,
    "ligero": 1.375,
    "moderado": 1.55,
    "alto": 1.725,
}
GRASA_PCT_ENERGIA = 0.25
KCAL_POR_GRASA = 9.0
KCAL_POR_CARBOHIDRATO = 4.0
KCAL_POR_PROTEINA = 4.0
GRUPOS_MICRONUTRIENTES = (
    (1, 3, None, "nino_1_3"),
    (4, 6, None, "nino_4_6"),
    (7, 8, None, "nino_7_8"),
    (9, 9, None, "nino_9"),
    (10, 10, "varon", "nino_varon_10"),
    (10, 10, "mujer", "nina_mujer_10"),
    (11, 11, "varon", "nino_varon_11"),
    (11, 11, "mujer", "nina_mujer_11"),
    (12, 13, "varon", "adol_varon_12_13"),
    (12, 13, "mujer", "adol_mujer_12_13"),
    (14, 14, "varon", "adol_varon_14"),
    (14, 14, "mujer", "adol_mujer_14"),
    (15, 17, "varon", "adol_varon_15_17"),
    (15, 17, "mujer", "adol_mujer_15_17"),
    (18, 29, "varon", "joven_varon_18_29"),
    (18, 29, "mujer", "joven_mujer_18_29"),
    (30, 49, "varon", "adulto_varon_30_49"),
    (30, 49, "mujer", "adulto_mujer_30_49"),
    (50, 59, "varon", "adulto_varon_50_59"),
    (50, 59, "mujer", "adulto_mujer_50_59"),
    (60, None, "varon", "mayor_varon_60"),
    (60, None, "mujer", "mayor_mujer_60"),
)
MICRONUTRIENTES = ("hierro", "calcio", "vitamina_a", "vitamina_c")


def cargar_configuracion() -> dict:
    return json.loads(CONFIG_RUTA.read_text(encoding="utf-8"))


def cargar_requerimientos_grupos() -> dict:
    catalogo = json.loads(CATALOGO_RUTA.read_text(encoding="utf-8"))
    tabla = {}
    for fila in catalogo["requerimientos"]:
        tabla[(fila["grupo_etario"], fila["nutriente"])] = float(
            fila["cantidad_diaria"])
    return tabla


def basal_adulto(peso_kg: float, estatura_cm: float, edad: int,
                 sexo: str) -> float:
    base = 10.0 * peso_kg + 6.25 * estatura_cm - 5.0 * edad
    return base + 5.0 if sexo == "varon" else base - 161.0


def basal_menor(peso_kg: float, edad: int, sexo: str) -> float:
    if edad < 3:
        return 59.512 * peso_kg - 30.4 if sexo == "varon" else (
            58.317 * peso_kg - 31.1)
    if edad < 10:
        return 22.706 * peso_kg + 504.3 if sexo == "varon" else (
            20.315 * peso_kg + 485.9)
    return 17.686 * peso_kg + 658.2 if sexo == "varon" else (
        13.384 * peso_kg + 692.6)


def pal_menor(edad: int, sexo: str, actividad: str,
              config: dict) -> float:
    datos = config["pal_menores"]
    fila = datos["valores_por_edad"][sexo][str(edad)]
    categoria = datos["mapeo_actividad"][actividad]
    if categoria in fila:
        return float(fila[categoria])
    return float(fila["moderada"])


def grupo_micronutrientes(edad: int, sexo: str) -> str:
    for minimo, maximo, sexo_grupo, nombre in GRUPOS_MICRONUTRIENTES:
        if edad < minimo:
            continue
        if maximo is not None and edad > maximo:
            continue
        if sexo_grupo is not None and sexo != sexo_grupo:
            continue
        return nombre
    raise ValueError(f"sin grupo etario para edad {edad} y sexo {sexo}")


def requerimientos_persona(persona: dict) -> dict:
    config = cargar_configuracion()
    edad = int(persona["edad"])
    sexo = persona["sexo"]
    peso = float(persona["peso_kg"])
    actividad = persona.get("actividad", "moderado")
    if edad >= 18:
        basal = basal_adulto(peso, float(persona["estatura_cm"]), edad, sexo)
        factor = FACTORES_ACTIVIDAD[actividad]
        factor_crecimiento = 1.0
    else:
        basal = basal_menor(peso, edad, sexo)
        factor = pal_menor(edad, sexo, actividad, config)
        factor_crecimiento = float(config["factor_crecimiento_menores"])
    kcal = basal * factor * factor_crecimiento
    proteina = config["proteina_basal_g_por_kg"] * peso
    grasa = GRASA_PCT_ENERGIA * kcal / KCAL_POR_GRASA
    kcal_restante = kcal - proteina * KCAL_POR_PROTEINA - grasa * KCAL_POR_GRASA
    carbohidrato = max(
        kcal_restante / KCAL_POR_CARBOHIDRATO,
        config["carbohidrato_piso_g_dia"],
    )
    tabla = cargar_requerimientos_grupos()
    grupo = grupo_micronutrientes(edad, sexo)
    requerimientos = {
        "kcal": round(kcal, 1),
        "proteina": round(proteina, 1),
        "grasa": round(grasa, 1),
        "carbohidrato": round(carbohidrato, 1),
    }
    for nutriente in MICRONUTRIENTES:
        requerimientos[nutriente] = tabla[(grupo, nutriente)]
    return requerimientos
