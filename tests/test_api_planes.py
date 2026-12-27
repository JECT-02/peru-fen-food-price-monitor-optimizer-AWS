import json
import unittest

from src.api_planes import (
    construir_alimentos,
    derivar_pisos_y_techos,
    escala_temporal,
    ids_excluidos,
    metas_semanales,
    presupuesto_del_horizonte,
    requerimientos_semanales,
)

CONFIG = {
    "carbohidrato_piso_g_dia": 130.0,
    "grasa_pct_energia_min": 0.2,
    "limites_superiores": {"hierro": 45.0, "calcio": 2500.0,
                           "vitamina_a": 3000.0, "vitamina_c": 2000.0},
}

CATALOGO = [
    {"id": 1, "nombre": "Arroz grano blanco", "grupo": "Cereales y derivados",
     "nutrientes": {"kcal": 358.0, "proteina": 7.8, "grasa": 0.7,
                    "carbohidrato": 77.6, "hierro": 3.6, "calcio": 6.0,
                    "vitamina_a": 0.0, "vitamina_c": 0.9},
     "desperdicio": 0.0, "porcion_minima_g": 50.0, "porcion_maxima_g": 3500.0},
    {"id": 2, "nombre": "Queso fresco", "grupo": "Lacteos y huevos",
     "nutrientes": {"kcal": 264.0, "proteina": 24.0, "grasa": 20.0,
                    "carbohidrato": 2.0, "hierro": 0.5, "calcio": 700.0,
                    "vitamina_a": 200.0, "vitamina_c": 0.0},
     "desperdicio": 0.0, "porcion_minima_g": 50.0, "porcion_maxima_g": 3500.0},
    {"id": 3, "nombre": "Atun en aceite", "grupo": "Carnes y pescados",
     "nutrientes": {"kcal": 300.0, "proteina": 26.0, "grasa": 22.0,
                    "carbohidrato": 0.0, "hierro": 1.0, "calcio": 10.0,
                    "vitamina_a": 50.0, "vitamina_c": 0.0},
     "desperdicio": 0.0, "porcion_minima_g": 50.0, "porcion_maxima_g": 3500.0},
]


def construir_alimentos_falso(items):
    class TablaFalsa:
        def query(self, **kwargs):
            pk = kwargs["ExpressionAttributeValues"][":pk"]
            return {"Items": [i for i in items if i["pk"] == pk]}

    return construir_alimentos(None, None, CATALOGO, tabla=TablaFalsa())


class PruebasApiPlanes(unittest.TestCase):
    def test_deriva_pisos_y_techos_con_dias(self):
        pisos, techos = derivar_pisos_y_techos(
            {"kcal": 2000.0}, CONFIG, 7)
        self.assertAlmostEqual(pisos["carbohidrato"], 910.0)
        self.assertAlmostEqual(pisos["grasa"], 311.11, places=1)
        self.assertAlmostEqual(techos["hierro"], 315.0)

    def test_requerimientos_y_metas_se_escalan_por_dias(self):
        semana = requerimientos_semanales({"kcal": 2000.0, "proteina": 56.0}, 7)
        self.assertEqual(semana, {"kcal": 14000.0, "proteina": 392.0})
        metas = metas_semanales(
            {"proteina": {"operador": ">=", "valor_dia": 154.0}}, 7)
        self.assertEqual(metas, {"proteina": (">=", 1078.0)})

    def test_escala_temporal_ajusta_topes_al_horizonte(self):
        self.assertAlmostEqual(escala_temporal(7), 1.0)
        self.assertAlmostEqual(escala_temporal(3), 3 / 7)
        self.assertAlmostEqual(escala_temporal(14), 2.0)

    def test_presupuesto_se_escala_al_horizonte(self):
        self.assertEqual(presupuesto_del_horizonte(140.0, 7), 140.0)
        self.assertEqual(presupuesto_del_horizonte(140.0, 3), 60.0)
        self.assertIsNone(presupuesto_del_horizonte(None, 7))

    def test_ids_excluidos_por_alergia_y_grupo(self):
        alimentos = [
            {"id": 1, "nombre": "Arroz grano blanco",
             "grupo": "Cereales y derivados"},
            {"id": 2, "nombre": "Queso fresco", "grupo": "Lacteos y huevos"},
            {"id": 3, "nombre": "Atun en aceite", "grupo": "Carnes y pescados"},
        ]
        ids = ids_excluidos(alimentos, ("queso",), ("carnes",))
        self.assertEqual(ids, (2, 3))

    def test_ids_excluidos_sin_coincidencias(self):
        alimentos = [{"id": 1, "nombre": "Arroz grano blanco",
                      "grupo": "Cereales y derivados"}]
        self.assertEqual(ids_excluidos(alimentos, ("man",), ("gluten",)), ())

    def test_construir_alimentos_desde_precio_min(self):
        items = [{"pk": "PRICE#Arroz grano blanco", "precio_min": "4.50",
                  "fecha": "2026-12-21"}]
        alimentos, excluidos, _ = construir_alimentos_falso(items)
        self.assertEqual(len(alimentos), 1)
        self.assertEqual(alimentos[0]["precio_por_gramo"], 0.0045)
        self.assertEqual([e[0] for e in excluidos], ["Queso fresco",
                                                     "Atun en aceite"])

    def test_construir_alimentos_excluye_precio_invalido(self):
        items = [{"pk": "PRICE#Arroz grano blanco", "precio_min": "0",
                  "fecha": "2026-12-21"}]
        alimentos, excluidos, _ = construir_alimentos_falso(items)
        self.assertEqual(alimentos, [])
        self.assertEqual(excluidos[0][1], "precio ausente o invalido")


if __name__ == "__main__":
    unittest.main()
