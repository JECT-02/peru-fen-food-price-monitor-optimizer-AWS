import unittest
from unittest.mock import MagicMock, patch

from src.dynamodb_loader import handler


def respuesta(columnas, filas):
    encabezado = {"Data": [{"VarCharValue": ""} for _ in columnas]}
    return {
        "ResultSet": {
            "ResultSetMetadata": {
                "ColumnInfo": [{"Label": c} for c in columnas]
            },
            "Rows": [encabezado]
            + [{"Data": [{"VarCharValue": v} for v in fila]}
               for fila in filas],
        }
    }


class TablaFalsa:
    def __init__(self):
        self.items = []

    def put_item(self, Item):
        self.items.append(Item)


class PruebasDynamodbLoader(unittest.TestCase):
    def ejecutar(self, columnas, filas):
        tabla = TablaFalsa()
        athena = MagicMock()
        athena.get_query_results.return_value = respuesta(columnas, filas)
        with patch("src.dynamodb_loader.boto3") as boto_falso:
            dynamo = MagicMock()
            dynamo.Table.return_value = tabla
            boto_falso.resource.return_value = dynamo
            boto_falso.client.return_value = athena
            resultado = handler(
                {"tabla": "t", "query_execution_id": "q-1"}, None)
        return resultado, tabla

    def test_carga_precios_con_cambios(self):
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "cambio_7d", "cambio_30d")
        filas = [("Arroz grano blanco", "2026-12-25", "4.20", "4.90",
                  "4.50", "0.0521", "0.1200")]
        resultado, tabla = self.ejecutar(columnas, filas)
        self.assertEqual(resultado, {"escritos": 1})
        item = tabla.items[0]
        self.assertEqual(item["pk"], "PRICE#Arroz grano blanco")
        self.assertEqual(item["cambio_7d"], "0.0521")
        self.assertEqual(item["cambio_30d"], "0.1200")
        self.assertEqual(item["fuente"], "gold")

    def test_carga_sin_cambios_omite_campos(self):
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "cambio_7d", "cambio_30d")
        filas = [("Tomate", "2026-12-25", "3.00", "3.60", "3.20", "", "")]
        _, tabla = self.ejecutar(columnas, filas)
        item = tabla.items[0]
        self.assertNotIn("cambio_7d", item)
        self.assertNotIn("cambio_30d", item)
        self.assertEqual(item["precio_min"], "3.00")


if __name__ == "__main__":
    unittest.main()
