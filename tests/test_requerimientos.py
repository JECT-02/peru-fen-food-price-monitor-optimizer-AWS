import json
import unittest
from pathlib import Path

from src.requerimientos import (
    basal_adulto,
    basal_menor,
    grupo_micronutrientes,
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
        self.assertAlmostEqual(req["carbohidrato"], 344.7, places=1)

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
        self.assertAlmostEqual(req["kcal"], 1473.9, places=1)
        self.assertAlmostEqual(req["proteina"], 20.0, places=1)

    def test_carbohidrato_piso_en_energia_baja(self):
        persona = {"edad": 2, "sexo": "varon", "peso_kg": 12.0,
                   "estatura_cm": 87.0, "actividad": "sedentario"}
        req = requerimientos_persona(persona)
        self.assertGreaterEqual(req["carbohidrato"], 130.0)
        self.assertAlmostEqual(req["carbohidrato"], 130.0, places=1)

    def test_micronutrientes_de_la_tabla_ins(self):
        persona = {"edad": 35, "sexo": "varon", "peso_kg": 70.0,
                   "estatura_cm": 170.0, "actividad": "moderado"}
        req = requerimientos_persona(persona)
        self.assertEqual(req["hierro"], tabla_grupo("adulto_varon_30_59",
                                                    "hierro"))
        self.assertEqual(req["calcio"], tabla_grupo("adulto_varon_30_59",
                                                    "calcio"))
        menor = requerimientos_persona({"edad": 7, "sexo": "mujer",
                                        "peso_kg": 25.0,
                                        "estatura_cm": 122.0,
                                        "actividad": "ligero"})
        self.assertEqual(menor["calcio"], tabla_grupo("nina_mujer_5",
                                                      "calcio"))

    def test_basales_coherentes_con_los_factores(self):
        self.assertAlmostEqual(basal_adulto(70.0, 170.0, 30, "varon"),
                               1617.5, places=1)
        self.assertAlmostEqual(basal_adulto(60.0, 160.0, 30, "mujer"),
                               1289.0, places=1)
        self.assertAlmostEqual(basal_menor(25.0, 7, "varon"),
                               1071.95, places=2)

    def test_grupo_micronutrientes_por_edad_y_sexo(self):
        self.assertEqual(grupo_micronutrientes(35, "varon"),
                         "adulto_varon_30_59")
        self.assertEqual(grupo_micronutrientes(70, "mujer"),
                         "adulto_mujer_30_49")
        self.assertEqual(grupo_micronutrientes(7, "varon"), "nino_varon_7")
        self.assertEqual(grupo_micronutrientes(5, "mujer"), "nina_mujer_5")


if __name__ == "__main__":
    unittest.main()
