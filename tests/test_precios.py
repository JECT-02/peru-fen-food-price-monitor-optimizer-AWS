import json
import unittest
from datetime import date
from unittest.mock import patch

from src.api_planes import handler, listar_precios


class TablaFalsa:
    def __init__(self, items):
        self.items = items

    def scan(self, **kwargs):
        def prefijos_de(expresion):
            salida = []
            for valor in expresion.get("values", []):
                if hasattr(valor, "get_expression"):
                    salida.extend(prefijos_de(valor.get_expression()))
                elif isinstance(valor, str) and valor.endswith("#"):
                    salida.append(valor)
            return salida

        prefijos = prefijos_de(
            kwargs["FilterExpression"].get_expression())
        return {"Items": [i for i in self.items
                          if any(str(i.get("pk", "")).startswith(prefijo)
                                 for prefijo in prefijos)]}


def tabla_de_ejemplo() -> TablaFalsa:
    return TablaFalsa([
        {"pk": "PRICE#Arroz grano blanco", "fecha": "2026-12-24",
         "precio_min": "4.20", "precio_max": "4.90",
         "precio_mediana": "4.50", "fuente": "plazavea"},
        {"pk": "PRICE#Pollo eviscerado", "fecha": "2026-12-25",
         "precio_min": "8.10", "precio_max": "9.00",
         "precio_mediana": "8.50", "fuente": "metro"},
        {"pk": "PRICE#Tomate", "fecha": "2026-12-25",
         "precio_min": "3.00", "precio_max": "3.60",
         "precio_mediana": "3.20", "fuente": "plazavea"},
        {"pk": "NUTRI#Arroz grano blanco", "grupo": "Cereales y derivados"},
        {"pk": "NUTRI#Pollo eviscerado", "grupo": "Carnes y pescados"},
        {"pk": "NUTRI#Tomate", "grupo": "Hortalizas"},
    ])


def listar_precios_falso() -> dict:
    class DinamicaFalsa:
        def Table(self, nombre):
            return tabla_de_ejemplo()

    return listar_precios(DinamicaFalsa(), "t")


class PruebasPrecios(unittest.TestCase):
    def test_listar_precios_devuelve_version_y_edad(self):
        datos = listar_precios_falso()
        self.assertEqual(datos["version_datos"], "2026-12-25")
        self.assertEqual(
            datos["edad_datos_dias"],
            (date.today() - date(2026, 12, 25)).days)
        nombres = [p["alimento"] for p in datos["precios"]]
        self.assertEqual(nombres, sorted(nombres))
        arroz = datos["precios"][0]
        self.assertEqual(arroz["grupo"], "Cereales y derivados")
        self.assertEqual(arroz["precio_min"], 4.2)
        self.assertEqual(arroz["fuente"], "plazavea")

    def test_lista_vacia_sin_datos(self):
        class TablaVacia(TablaFalsa):
            def scan(self, **kwargs):
                return {"Items": []}

        class DinamicaFalsa:
            def Table(self, nombre):
                return TablaVacia([])

        datos = listar_precios(DinamicaFalsa(), "t")
        self.assertIsNone(datos["version_datos"])
        self.assertIsNone(datos["edad_datos_dias"])
        self.assertEqual(datos["precios"], [])

    def test_handler_dirige_get_precios(self):
        with patch.dict("os.environ", {"DYNAMODB_TABLE": "t"}), \
             patch("src.api_planes.boto3.resource") as _recurso, \
             patch("src.api_planes.listar_precios",
                   return_value={"version_datos": None,
                                 "edad_datos_dias": None,
                                 "precios": []}):
            respuesta = handler({"routeKey": "GET /precios"}, None)
        self.assertEqual(respuesta["statusCode"], 200)
        cuerpo = json.loads(respuesta["body"])
        self.assertEqual(cuerpo["precios"], [])

    def test_precio_incluye_cambio_7d_si_existe(self):
        class TablaConCambio(TablaFalsa):
            def __init__(self):
                super().__init__([
                    {"pk": "PRICE#Tomate", "fecha": "2026-12-25",
                     "precio_min": "3.00", "precio_max": "3.60",
                     "precio_mediana": "3.20", "cambio_7d": "0.0521",
                     "fuente": "gold"},
                ])

        class DinamicaCambio:
            def Table(self, nombre):
                return TablaConCambio()

        datos = listar_precios(DinamicaCambio(), "t")
        self.assertEqual(datos["precios"][0]["cambio_7d"], 0.0521)

    def test_handler_dirige_post_planes(self):
        with patch("src.api_planes.plan",
                   return_value={"statusCode": 200, "body": "{}"}) as fan:
            respuesta = handler({"routeKey": "POST /planes"}, None)
        self.assertEqual(respuesta, {"statusCode": 200, "body": "{}"})
        self.assertTrue(fan.called)


if __name__ == "__main__":
    unittest.main()

