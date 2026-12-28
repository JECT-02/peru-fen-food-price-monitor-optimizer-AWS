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
    def __init__(self, previos=None):
        self.items = list(previos or [])

    def put_item(self, Item):
        self.items.append(Item)

    def query(self, **kwargs):
        pk = kwargs["ExpressionAttributeValues"][":pk"]
        return {"Items": [i for i in self.items if i["pk"] == pk]}

    def delete_item(self, Key):
        self.items = [i for i in self.items
                      if not (i["pk"] == Key["pk"]
                              and i["fecha"] == Key["fecha"])]


class PruebasDynamodbLoader(unittest.TestCase):
    def ejecutar(self, columnas, filas, paginas=None):
        tabla = TablaFalsa()
        athena = MagicMock()
        if paginas is None:
            athena.get_query_results.return_value = respuesta(columnas, filas)
        else:
            athena.get_query_results.side_effect = [
                respuesta(columnas, fila) if isinstance(fila, list) and fila
                and isinstance(fila[0], tuple) else fila
                for fila in paginas
            ]
        with patch("src.dynamodb_loader.boto3") as boto_falso:
            dynamo = MagicMock()
            dynamo.Table.return_value = tabla
            boto_falso.resource.return_value = dynamo
            boto_falso.client.return_value = athena
            resultado = handler(
                {"tabla": "t", "query_execution_id": "q-1"}, None)
        return resultado, tabla, athena

    def test_carga_precios_con_cambios(self):
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "cambio_7d", "cambio_30d")
        filas = [("Arroz grano blanco", "2026-12-25", "4.20", "4.90",
                  "4.50", "0.0521", "0.1200")]
        resultado, tabla, _ = self.ejecutar(columnas, filas)
        self.assertEqual(resultado, {"escritos": 1})
        self.assertEqual(len(tabla.items), 2)
        item = tabla.items[0]
        self.assertEqual(item["pk"], "PRICE#Arroz grano blanco")
        self.assertEqual(item["fecha"], "actual")
        self.assertEqual(item["fecha_precio"], "2026-12-25")
        self.assertEqual(item["cambio_7d"], "0.0521")
        self.assertEqual(item["cambio_30d"], "0.1200")
        self.assertEqual(item["fuente"], "gold")
        historia = tabla.items[1]
        self.assertEqual(historia["pk"], "HIST#Arroz grano blanco")
        self.assertEqual(historia["fecha"], "2026-12-25")
        self.assertEqual(historia["precio_min"], "4.20")
        self.assertEqual(historia["fuente"], "gold")
        self.assertIsInstance(historia["expires_at"], int)

    def test_carga_sin_cambios_omite_campos(self):
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "cambio_7d", "cambio_30d")
        filas = [("Tomate", "2026-12-25", "3.00", "3.60", "3.20", "", "")]
        _, tabla, _ = self.ejecutar(columnas, filas)
        item = tabla.items[0]
        self.assertNotIn("cambio_7d", item)
        self.assertNotIn("cambio_30d", item)
        self.assertEqual(item["precio_min"], "3.00")

    def test_carga_persiste_unidad_y_soporta_columna_ausente(self):
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "unidad", "cambio_7d", "cambio_30d")
        filas = [("Leche fresca", "2026-12-25", "4.20", "4.90",
                  "4.50", "L", "", "")]
        _, tabla, _ = self.ejecutar(columnas, filas)
        self.assertEqual(tabla.items[0]["unidad"], "L")
        self.assertEqual(tabla.items[1]["unidad"], "L")
        self.assertEqual(tabla.items[0]["pk"], "PRICE#Leche fresca")

    def test_carga_pagina_resultados_de_athena(self):
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "cambio_7d", "cambio_30d")
        pagina_1 = respuesta(columnas, [
            ("Arroz", "2026-12-25", "4.20", "4.90", "4.50", "0.05", ""),
        ])
        pagina_1["NextToken"] = "token-2"
        pagina_2 = respuesta(columnas, [
            ("Tomate", "2026-12-25", "3.00", "3.60", "3.20", "", ""),
        ])
        resultado, tabla, athena = self.ejecutar(
            columnas, None, paginas=[pagina_1, pagina_2])
        self.assertEqual(resultado, {"escritos": 2})
        self.assertEqual(len(tabla.items), 4)
        self.assertEqual(athena.get_query_results.call_count, 2)
        primera = athena.get_query_results.call_args_list[0].kwargs
        segunda = athena.get_query_results.call_args_list[1].kwargs
        self.assertNotIn("NextToken", primera)
        self.assertEqual(segunda["NextToken"], "token-2")
        self.assertEqual([i["pk"] for i in tabla.items],
                         ["PRICE#Arroz", "HIST#Arroz",
                          "PRICE#Tomate", "HIST#Tomate"])


    def test_elimina_precio_heredado_con_fecha_en_clave(self):
        tabla = TablaFalsa([{
            "pk": "PRICE#Arroz grano blanco", "fecha": "2026-12-24",
            "precio_min": "4.00"}])
        athena = MagicMock()
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "cambio_7d", "cambio_30d")
        athena.get_query_results.return_value = respuesta(
            columnas, [("Arroz grano blanco", "2026-12-25", "4.20",
                        "4.90", "4.50", "", "")])
        with patch("src.dynamodb_loader.boto3") as boto_falso:
            dynamo = MagicMock()
            dynamo.Table.return_value = tabla
            boto_falso.resource.return_value = dynamo
            boto_falso.client.return_value = athena
            handler({"tabla": "t", "query_execution_id": "q-1"}, None)
        precios = [i for i in tabla.items
                   if i["pk"] == "PRICE#Arroz grano blanco"]
        self.assertEqual([i["fecha"] for i in precios], ["actual"])

    def test_varias_fechas_escribe_price_solo_para_la_ultima(self):
        columnas = ("canonical_food_id", "fecha", "precio_min", "precio_max",
                    "precio_mediana", "cambio_7d", "cambio_30d")
        filas = [
            ("Arroz", "2026-12-24", "4.00", "4.80", "4.40", "", ""),
            ("Arroz", "2026-12-25", "4.20", "4.90", "4.50", "0.05", ""),
        ]
        _, tabla, _ = self.ejecutar(columnas, filas)
        precios = [i for i in tabla.items if i["pk"].startswith("PRICE#")]
        historia = [i for i in tabla.items if i["pk"].startswith("HIST#")]
        self.assertEqual(len(precios), 1)
        self.assertEqual(precios[0]["fecha"], "actual")
        self.assertEqual(precios[0]["fecha_precio"], "2026-12-25")
        self.assertEqual(len(historia), 2)


if __name__ == "__main__":
    unittest.main()
