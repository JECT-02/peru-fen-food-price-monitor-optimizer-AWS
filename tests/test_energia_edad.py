import json
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ENERGIA = json.loads((RAIZ / "docs" / "minsa_energia_edad.json")
                     .read_text(encoding="utf-8"))
CATALOGO = json.loads((RAIZ / "data" / "catalogo_nutricional.json")
                      .read_text(encoding="utf-8"))


def filas_de(sexo: str, etiqueta: str) -> list:
    return [f for f in ENERGIA
            if f["sexo"] == sexo and f["edad_etiqueta"] == etiqueta]


class PruebasEnergiaEdad(unittest.TestCase):
    def test_varon_0_meses_tres_areas_iguales(self):
        filas = filas_de("varon", "0 m")
        self.assertEqual({f["area"] for f in filas},
                         {"urbana", "rural", "nacional"})
        self.assertTrue(all(f["kcal"] == 369 for f in filas))
        self.assertIsNone(filas[0]["nivel_actividad"])

    def test_varon_15_anios_siete_niveles(self):
        filas = filas_de("varon", "15 años")
        self.assertEqual(len(filas), 7)
        por_clave = {(f["area"], f["nivel_actividad"]): f["kcal"]
                     for f in filas}
        self.assertEqual(por_clave[("urbana", "ligera")], 2531)
        self.assertEqual(por_clave[("urbana", "no_ligera")], 3008)
        self.assertEqual(por_clave[("rural", "ligera")], 2417)
        self.assertEqual(por_clave[("rural", "no_ligera")], 2929)
        self.assertEqual(por_clave[("nacional", None)], 2660)

    def test_mujer_30_59_coincide_con_el_documento(self):
        por_clave = {(f["area"], f["nivel_actividad"]): f["kcal"]
                     for f in filas_de("mujer", "30 a 59 años")}
        self.assertEqual(por_clave[("urbana", "ligera")], 1950)
        self.assertEqual(por_clave[("urbana", "no_ligera")], 2327)
        self.assertEqual(por_clave[("rural", "promedio")], 2217)
        self.assertEqual(por_clave[("nacional", None)], 2080)

    def test_gestantes_y_lactancia_fuera_de_alcance(self):
        etiquetas = {f["edad_etiqueta"] for f in ENERGIA}
        self.assertFalse(any("Trimestre" in e for e in etiquetas))
        self.assertFalse(any("meses de" in e.lower() for e in etiquetas))

    def test_rangos_de_meses_coherentes(self):
        esperados = {"0 m": (0, 0), "5 años": (60, 71),
                     "6 años": (72, 83), "17 años": (204, 215),
                     "18 a 29 años": (216, 359),
                     "30 a 59 años": (360, 719),
                     "60 a + años": (720, None)}
        for etiqueta, (minimo, maximo) in esperados.items():
            for sexo in ("varon", "mujer"):
                filas = filas_de(sexo, etiqueta)
                self.assertTrue(filas, f"{sexo} {etiqueta}")
                self.assertEqual(filas[0]["edad_meses_min"], minimo, etiqueta)
                self.assertEqual(filas[0]["edad_meses_max"], maximo, etiqueta)

    def test_catalogo_exporta_energia_por_edad(self):
        exportada = CATALOGO.get("energia_por_edad", [])
        self.assertEqual(len(exportada), len(ENERGIA))
        self.assertEqual(CATALOGO["fuente_energia_por_edad"],
                         "Anexo 2, Requerimientos de energia para la "
                         "poblacion peruana, CENAN-INS 2012/2015")


if __name__ == "__main__":
    unittest.main()
