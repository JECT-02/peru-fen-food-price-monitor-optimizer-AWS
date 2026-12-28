import json
import unittest
from pathlib import Path

from src.requerimientos import (
    basal_adulto,
    basal_menor,
    cargar_configuracion,
    grupo_micronutrientes,
    pal_menor,
    requerimientos_persona,
)

RAIZ = Path(__file__).resolve().parents[1]
CATALOGO = json.loads((RAIZ / "data" / "catalogo_nutricional.json")
                      .read_text(encoding="utf-8"))


def tabla_grupo(grupo: str, nutriente: str) -> float:
    for fila in CATALOGO["requerimientos"]:
        if fila["grupo_etario"] == grupo and fila["nutriente"] == nutriente:
            return float(fila["cantidad_diaria"])
    raise AssertionError(f"grupo ausente: {grupo}/{nutriente}")


class PruebasRequerimientos(unittest.TestCase):
    def test_adulto_mifflin_con_pal(self):
        persona = {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                   "estatura_cm": 170.0, "actividad": "moderado"}
        req = requerimientos_persona(persona)
        self.assertAlmostEqual(req["kcal"], 2507.1, places=1)
        self.assertAlmostEqual(req["proteina"], 56.0, places=1)
        self.assertAlmostEqual(req["grasa"], 69.6, places=1)
        self.assertAlmostEqual(req["carbohidrato"], 414.1, places=1)

    def test_adulta_ligero(self):
        persona = {"edad": 30, "sexo": "mujer", "peso_kg": 60.0,
                   "estatura_cm": 160.0, "actividad": "ligero"}
        req = requerimientos_persona(persona)
        self.assertAlmostEqual(req["kcal"], 1772.4, places=1)
        self.assertAlmostEqual(req["proteina"], 48.0, places=1)

    def test_menor_schofield_por_tramo(self):
        persona = {"edad": 7, "sexo": "varon", "peso_kg": 25.0,
                   "estatura_cm": 122.0, "actividad": "ligero"}
        req = requerimientos_persona(persona)
        self.assertAlmostEqual(req["kcal"], 1461.6, places=1)
        self.assertAlmostEqual(req["proteina"], 20.0, places=1)

    def test_menor_mujer_schofield_por_tramo(self):
        self.assertAlmostEqual(
            basal_menor(12.0, 2, "mujer"),
            58.317 * 12.0 - 31.1, places=3)
        self.assertAlmostEqual(
            basal_menor(25.0, 7, "mujer"),
            20.315 * 25.0 + 485.9, places=3)
        self.assertAlmostEqual(
            basal_menor(50.0, 15, "mujer"),
            13.384 * 50.0 + 692.6, places=3)
        persona = {"edad": 7, "sexo": "mujer", "peso_kg": 25.0,
                   "estatura_cm": 122.0, "actividad": "ligero"}
        req = requerimientos_persona(persona)
        self.assertAlmostEqual(req["kcal"], 1355.0, places=1)

    def test_macros_suman_la_energia_calculada(self):
        for persona in (
                {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                 "estatura_cm": 170.0, "actividad": "moderado"},
                {"edad": 4, "sexo": "varon", "peso_kg": 16.0,
                 "estatura_cm": 103.0, "actividad": "ligero"}):
            req = requerimientos_persona(persona)
            energia = (req["proteina"] * 4.0 + req["grasa"] * 9.0
                       + req["carbohidrato"] * 4.0)
            self.assertAlmostEqual(energia, req["kcal"], delta=1.0)

    def test_carbohidrato_piso_en_energia_baja(self):
        persona = {"edad": 1, "sexo": "varon", "peso_kg": 5.0,
                   "estatura_cm": 60.0, "actividad": "sedentario"}
        req = requerimientos_persona(persona)
        self.assertGreaterEqual(req["carbohidrato"], 130.0)
        self.assertAlmostEqual(req["carbohidrato"], 130.0, places=1)

    def test_menor_aplica_pal_fao_y_factor_crecimiento(self):
        config = cargar_configuracion()
        self.assertEqual(config["factor_crecimiento_menores"], 1.01)
        self.assertEqual(
            pal_menor(10, "varon", "ligero", config), 1.45)
        self.assertEqual(
            pal_menor(10, "varon", "moderado", config), 1.70)
        self.assertEqual(
            pal_menor(10, "varon", "alto", config), 1.95)
        self.assertEqual(
            pal_menor(4, "varon", "ligero", config), 1.50)
        base = {"edad": 10, "sexo": "varon", "peso_kg": 33.0,
                "estatura_cm": 140.0}
        ligero = requerimientos_persona({**base, "actividad": "ligero"})
        moderado = requerimientos_persona({**base, "actividad": "moderado"})
        alto = requerimientos_persona({**base, "actividad": "alto"})
        sedentario = requerimientos_persona(
            {**base, "actividad": "sedentario"})
        self.assertEqual(sedentario["kcal"], ligero["kcal"])
        self.assertLess(ligero["kcal"], moderado["kcal"])
        self.assertLess(moderado["kcal"], alto["kcal"])
        basal = basal_menor(33.0, 10, "varon")
        self.assertAlmostEqual(
            ligero["kcal"], round(basal * 1.45 * 1.01, 1), places=1)

    def test_micronutrientes_de_la_tabla_ins(self):
        persona = {"edad": 35, "sexo": "varon", "peso_kg": 70.0,
                   "estatura_cm": 170.0, "actividad": "moderado"}
        req = requerimientos_persona(persona)
        self.assertEqual(req["hierro"], tabla_grupo("adulto_varon_30_49",
                                                    "hierro"))
        self.assertEqual(req["calcio"], tabla_grupo("adulto_varon_30_49",
                                                    "calcio"))
        menor = requerimientos_persona({"edad": 7, "sexo": "mujer",
                                        "peso_kg": 25.0,
                                        "estatura_cm": 122.0,
                                        "actividad": "ligero"})
        self.assertEqual(menor["calcio"], tabla_grupo("nino_7_8", "calcio"))
        self.assertEqual(menor["hierro"], tabla_grupo("nino_7_8", "hierro"))

    def test_basales_coherentes_con_los_factores(self):
        self.assertAlmostEqual(basal_adulto(70.0, 170.0, 30, "varon"),
                               1617.5, places=1)
        self.assertAlmostEqual(basal_adulto(60.0, 160.0, 30, "mujer"),
                               1289.0, places=1)
        self.assertAlmostEqual(basal_menor(25.0, 7, "varon"),
                               1071.95, places=2)

    def test_grupo_micronutrientes_por_edad_y_sexo(self):
        self.assertEqual(grupo_micronutrientes(35, "varon"),
                         "adulto_varon_30_49")
        self.assertEqual(grupo_micronutrientes(70, "mujer"),
                         "mayor_mujer_60")
        self.assertEqual(grupo_micronutrientes(7, "varon"), "nino_7_8")
        self.assertEqual(grupo_micronutrientes(5, "mujer"), "nino_4_6")
        self.assertEqual(grupo_micronutrientes(15, "mujer"),
                         "adol_mujer_15_17")
        self.assertEqual(grupo_micronutrientes(10, "varon"),
                         "nino_varon_10")
        self.assertEqual(grupo_micronutrientes(11, "mujer"),
                         "nina_mujer_11")
        self.assertEqual(grupo_micronutrientes(29, "varon"),
                         "joven_varon_18_29")


if __name__ == "__main__":
    unittest.main()
