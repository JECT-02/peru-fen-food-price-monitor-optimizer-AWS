import json
import unittest
from unittest import mock

from src.catalogo_loader import cargar_catalogo, handler


class TablaFalsa:
    def __init__(self):
        self.items = []

    def put_item(self, Item):
        self.items.append(Item)


class PruebasCatalogoLoader(unittest.TestCase):
    def test_carga_catalogo_versionado_si_no_viene_en_evento(self):
        catalogo = cargar_catalogo({})
        self.assertEqual(len(catalogo["alimentos"]), 72)

    def test_handler_usa_catalogo_versionado_y_tabla_del_evento(self):
        tabla = TablaFalsa()

        class DynFalsa:
            def Table(self, nombre):
                return tabla

        with mock.patch("src.catalogo_loader.boto3.resource",
                        return_value=DynFalsa()):
            resultado = handler({"tabla": "t"}, None)
        self.assertEqual(resultado["escritos"], 72)
        self.assertEqual(len(tabla.items), 72)
        self.assertTrue(all(i["pk"].startswith("NUTRI#")
                            for i in tabla.items))
        self.assertTrue(all(i["fecha"] == "actual" for i in tabla.items))
        self.assertTrue(all("expires_at" in i for i in tabla.items))

    def test_handler_acepta_catalogo_en_evento(self):
        tabla = TablaFalsa()

        class DynFalsa:
            def Table(self, nombre):
                return tabla

        catalogo = {"alimentos": [{
            "nombre": "Arroz grano blanco", "grupo": "Cereales y derivados",
            "nutrientes": {"kcal": 358}, "desperdicio": 0.0}]}
        with mock.patch("src.catalogo_loader.boto3.resource",
                        return_value=DynFalsa()):
            resultado = handler({"tabla": "t",
                                 "catalogo": json.loads(json.dumps(catalogo))},
                                None)
        self.assertEqual(resultado["escritos"], 1)
        from decimal import Decimal
        self.assertEqual(tabla.items[0]["composicion"]["kcal"],
                         Decimal("358"))
        self.assertEqual(tabla.items[0]["desperdicio"], Decimal("0.0"))


if __name__ == "__main__":
    unittest.main()
