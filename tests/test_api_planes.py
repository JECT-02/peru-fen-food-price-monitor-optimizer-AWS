import unittest

from src.api_planes import construir_alimentos, mapear_miembro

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
]


class TablaFalsa:
    def __init__(self, items):
        self.items = items

    def query(self, **kwargs):
        pk = kwargs["ExpressionAttributeValues"][":pk"]
        return {"Items": [i for i in self.items if i["pk"] == pk]}


class PruebasApiPlanes(unittest.TestCase):
    def test_mapear_miembro_adulto_y_nino(self):
        self.assertEqual(mapear_miembro(35, "varon"), "adulto_varon_30_59")
        self.assertEqual(mapear_miembro(40, "mujer"), "adulto_mujer_30_49")
        self.assertEqual(mapear_miembro(7, "varon"), "nino_varon_7")
        self.assertEqual(mapear_miembro(5, "mujer"), "nina_mujer_5")

    def test_mapear_miembro_fuera_de_rango_usa_adulto(self):
        self.assertEqual(mapear_miembro(80, "mujer"), "adulto_mujer_30_49")

    def test_construir_alimentos_desde_precio_min(self):
        items = [{"pk": "PRICE#Arroz grano blanco", "precio_min": "4.50",
                  "fecha": "2026-12-21"}]
        alimentos, excluidos = construir_alimentos(
            None, None, CATALOGO) if False else construir_alimentos_falso(items)
        self.assertEqual(len(alimentos), 1)
        self.assertEqual(alimentos[0]["precio_por_gramo"], 0.0045)
        self.assertEqual([e[0] for e in excluidos], ["Queso fresco"])

    def test_construir_alimentos_excluye_precio_invalido(self):
        items = [{"pk": "PRICE#Arroz grano blanco", "precio_min": "0",
                  "fecha": "2026-12-21"}]
        alimentos, excluidos = construir_alimentos_falso(items)
        self.assertEqual(alimentos, [])
        self.assertEqual(excluidos[0][1], "precio ausente o invalido")


def construir_alimentos_falso(items):
    from src.api_planes import construir_alimentos

    class TablaFalsa:
        def query(self, **kwargs):
            pk = kwargs["ExpressionAttributeValues"][":pk"]
            return {"Items": [i for i in items if i["pk"] == pk]}

    return construir_alimentos(None, None, CATALOGO,
                               tabla=TablaFalsa())


if __name__ == "__main__":
    unittest.main()
