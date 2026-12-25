import json
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATOS = json.loads((RAIZ / "docs" / "ins_micronutrientes_edad.json")
                   .read_text(encoding="utf-8"))

MICRONUTRIENTES = ("hierro", "calcio", "vitamina_a", "vitamina_c")


def grupos_para(edad: int, sexo: str) -> list:
    return [g for g in DATOS["grupos"]
            if g["edad_min"] <= edad
            and (g["edad_max"] is None or edad <= g["edad_max"])
            and (g["sexo"] == "comun" or g["sexo"] == sexo)]


class PruebasMicronutrientesEdad(unittest.TestCase):
    def test_cobertura_completa_de_edades_sin_huecos(self):
        for edad in range(1, 101):
            for sexo in ("varon", "mujer"):
                coincidencias = grupos_para(edad, sexo)
                self.assertEqual(len(coincidencias), 1,
                                 f"edad {edad} sexo {sexo}")

    def test_valores_plausibles(self):
        for grupo in DATOS["grupos"]:
            self.assertGreater(grupo["hierro"], 0, grupo["grupo"])
            self.assertLess(grupo["hierro"], 45.0, grupo["grupo"])
            self.assertGreaterEqual(grupo["calcio"], 400.0, grupo["grupo"])
            self.assertGreaterEqual(grupo["vitamina_a"], 300.0,
                                    grupo["grupo"])
            self.assertGreaterEqual(grupo["vitamina_c"], 15.0,
                                    grupo["grupo"])

    def test_hierro_mujer_adulta_refleja_biodisponibilidad(self):
        mujer = [g for g in DATOS["grupos"]
                 if g["grupo"] == "adulto_mujer_30_49"][0]
        varon = [g for g in DATOS["grupos"]
                 if g["grupo"] == "adulto_varon_30_49"][0]
        self.assertGreater(mujer["hierro"], varon["hierro"])

    def test_fuente_y_consecuencia_documentadas(self):
        self.assertIn("CENAN-INS", DATOS["fuente"])
        self.assertIn("10%", DATOS["convencion_hierro"])
        self.assertIn("0 a 11 meses", DATOS["fuera_de_alcance"])

    def test_catalogo_incluye_los_grupos_nuevos(self):
        catalogo = json.loads((RAIZ / "data" / "catalogo_nutricional.json")
                              .read_text(encoding="utf-8"))
        grupos_catalogo = {r["grupo_etario"]
                           for r in catalogo["requerimientos"]}
        for grupo in DATOS["grupos"]:
            self.assertIn(grupo["grupo"], grupos_catalogo)


if __name__ == "__main__":
    unittest.main()
