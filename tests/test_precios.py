import json
import unittest
from datetime import date
from datetime import datetime, timezone
from unittest.mock import patch

from src.api_planes import handler, listar_precios


class TablaFalsa:
    def __init__(self, items):
        self.items = items

    def query(self, **kwargs):
        pk = kwargs["ExpressionAttributeValues"][":pk"]
        items = [i for i in self.items if i.get("pk") == pk]
        items.sort(key=lambda i: i.get("fecha", ""), reverse=True)
        return {"Items": items[:kwargs.get("Limit", len(items))]}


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
        hoy = datetime.now(timezone.utc).date()
        self.assertEqual(
            datos["edad_datos_dias"],
            (hoy - date(2026, 12, 25)).days)
        nombres = [p["alimento"] for p in datos["precios"]]
        self.assertEqual(nombres, sorted(nombres))
        arroz = next(p for p in datos["precios"]
                     if p["alimento"] == "Arroz grano blanco")
        self.assertEqual(arroz["grupo"], "Cereales y derivados")
        self.assertEqual(arroz["precio_min"], 4.2)
        self.assertEqual(arroz["fuente"], "plazavea")

    def test_lista_vacia_sin_datos(self):
        class DinamicaFalsa:
            def Table(self, nombre):
                return TablaFalsa([])

        datos = listar_precios(DinamicaFalsa(), "t")
        self.assertIsNone(datos["version_datos"])
        self.assertIsNone(datos["edad_datos_dias"])
        self.assertEqual(datos["precios"], [])

    def test_precio_con_valor_sucio_no_rompe_y_expone_unidad(self):
        tabla = TablaFalsa([
            {"pk": "PRICE#Tomate", "fecha": "fecha-mala",
             "precio_min": "3.00", "precio_max": "3.60",
             "precio_mediana": "3.20", "cambio_7d": "abc",
             "unidad": "L", "fuente": "gold"},
        ])

        class Dinamica:
            def Table(self, nombre):
                return tabla

        datos = listar_precios(Dinamica(), "t")
        tomate = next(p for p in datos["precios"]
                      if p["alimento"] == "Tomate")
        self.assertIsNone(tomate["cambio_7d"])
        self.assertFalse(tomate["alerta_salto"])
        self.assertEqual(tomate["unidad"], "L")

    def test_precio_marca_alerta_de_salto(self):
        tabla = TablaFalsa([
            {"pk": "PRICE#Tomate", "fecha": "2026-12-25",
             "precio_min": "3.00", "precio_max": "3.60",
             "precio_mediana": "3.20", "cambio_7d": "0.45",
             "fuente": "gold"},
        ])

        class Dinamica:
            def Table(self, nombre):
                return tabla

        datos = listar_precios(Dinamica(), "t")
        tomate = next(p for p in datos["precios"]
                      if p["alimento"] == "Tomate")
        self.assertTrue(tomate["alerta_salto"])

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
        tabla = TablaFalsa([
            {"pk": "PRICE#Tomate", "fecha": "2026-12-25",
             "precio_min": "3.00", "precio_max": "3.60",
             "precio_mediana": "3.20", "cambio_7d": "0.0521",
             "fuente": "gold"},
        ])

        class DinamicaCambio:
            def Table(self, nombre):
                return tabla

        datos = listar_precios(DinamicaCambio(), "t")
        tomate = next(p for p in datos["precios"]
                      if p["alimento"] == "Tomate")
        self.assertEqual(tomate["cambio_7d"], 0.0521)

    def test_handler_dirige_post_planes(self):
        with patch("src.api_planes.plan",
                   return_value={"statusCode": 200, "body": "{}"}) as fan:
            respuesta = handler({"routeKey": "POST /planes"}, None)
        self.assertEqual(respuesta, {"statusCode": 200, "body": "{}"})
        self.assertTrue(fan.called)


if __name__ == "__main__":
    unittest.main()

