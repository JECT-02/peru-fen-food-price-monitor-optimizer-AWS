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
CARBOHIDRATO_PCT_ENERGIA = 0.55
KCAL_POR_GRASA = 9.0
KCAL_POR_CARBOHIDRATO = 4.0
GRUPO_ADULTO = {"varon": "adulto_varon_30_59", "mujer": "adulto_mujer_30_49"}
GRUPO_MENOR = {"varon": "nino_varon_7", "mujer": "nina_mujer_5"}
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
            22.699 * peso_kg + 499.9)
    return 17.686 * peso_kg + 658.2 if sexo == "varon" else (
        12.314 * peso_kg + 746.6)


def grupo_micronutrientes(edad: int, sexo: str) -> str:
    if edad >= 18:
        return GRUPO_ADULTO[sexo]
    return GRUPO_MENOR[sexo]


def requerimientos_persona(persona: dict) -> dict:
    config = cargar_configuracion()
    edad = int(persona["edad"])
    sexo = persona["sexo"]
    peso = float(persona["peso_kg"])
    factor = FACTORES_ACTIVIDAD[persona.get("actividad", "moderado")]
    if edad >= 18:
        basal = basal_adulto(peso, float(persona["estatura_cm"]), edad, sexo)
    else:
        basal = basal_menor(peso, edad, sexo)
    kcal = basal * factor
    proteina = config["proteina_basal_g_por_kg"] * peso
    grasa = GRASA_PCT_ENERGIA * kcal / KCAL_POR_GRASA
    carbohidrato = max(
        CARBOHIDRATO_PCT_ENERGIA * kcal / KCAL_POR_CARBOHIDRATO,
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
