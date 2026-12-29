import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from src.silver_lambda import (es_disponible, handler, llaves_del_dia,
                               normalizar_sisap, normalizar_vtex,
                               registrar_presentacion, validar)


class S3Falso:
    def __init__(self, llaves, cuerpos=None, cuerpo_por_defecto=None,
                 estados=None):
        self.llaves = llaves
        self.cuerpos = cuerpos or {}
        self.cuerpo_por_defecto = cuerpo_por_defecto
        self.estados = estados or {}
        self.get_calls = []
        self.put_calls = []

    def get_paginator(self, nombre):
        paginador = MagicMock()
        paginador.paginate.return_value = [
            {"Contents": [{"Key": k} for k in self.llaves]}]
        return paginador

    def head_object(self, Bucket, Key):
        estado = "200"
        for prefijo, valor in self.estados.items():
            if prefijo in Key:
                estado = valor
        return {"Metadata": {"status": estado}}

    def get_object(self, Bucket, Key):
        self.get_calls.append(Key)
        for prefijo, datos in self.cuerpos.items():
            if prefijo in Key:
                return {"Body": io.BytesIO(datos)}
        return {"Body": io.BytesIO(self.cuerpo_por_defecto or b"")}

    def put_object(self, Bucket, Key, Body):
        self.put_calls.append(Key)


CUERPO_VTEX = json.dumps([{
    "productName": "Arroz extra 5 kg",
    "categories": ["/Supermercado/Abarrotes/Cereales/Arroz"],
    "items": [{
        "name": "Bolsa 5 kg",
        "referenceCode": "sku-1",
        "ean": "1",
        "sellers": [{
            "commertialOffer": {
                "Price": 21.9, "ListPrice": 24.9,
                "Availablity": "available",
            }
        }],
    }],
}]).encode()

CUERPO_SISAP = (
    "<table><tr class=encabezado><td>Producto</td>"
    "<td>Variedad</td>"
    '<td class=numero>Precio Minimo <small>(S/. x Kg.)</small></td>'
    "</tr>"
    '<tr class=contenido><td rowspan=1>Papa</td>'
    '<td>Papa Blanca</td><td class=numero>2.80</td></tr>'
    "</table>").encode()


def dia_actual() -> tuple:
    hoy = datetime.now(timezone.utc)
    return hoy, (f"year={hoy.year}/month={hoy.month:02d}/"
                 f"day={hoy.day:02d}/hour={hoy.hour:02d}")


def s3_de_ejemplo():
    _, particion = dia_actual()
    ayer = datetime.now(timezone.utc) - timedelta(days=1)
    dia_ayer = (f"year={ayer.year}/month={ayer.month:02d}/"
                f"day={ayer.day:02d}/")
    return S3Falso(
        [f"bronze/vtex-plazavea/{particion}/1.json",
         f"bronze/sisap-santa_angeles/{dia_ayer}hora=10/1.html"],
        cuerpo_por_defecto=CUERPO_VTEX)


class PruebasSilverLambda(unittest.TestCase):
    def test_llaves_del_dia_solo_particion_de_hoy(self):
        llaves = llaves_del_dia(s3_de_ejemplo(), "bucket")
        self.assertEqual(len(llaves), 1)
        self.assertIn("vtex-plazavea", llaves[0])

    def test_handler_procesa_llaves_de_la_particion_del_dia(self):
        s3 = s3_de_ejemplo()
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s"}):
            resultado = handler({}, None)
        self.assertGreaterEqual(resultado["validos"], 1)
        self.assertEqual(len(s3.get_calls), 1)
        self.assertTrue(any("staging/" in k for k in s3.put_calls))

    def test_reprocesar_mismo_bronze_escribe_la_misma_clave_staging(self):
        s3 = s3_de_ejemplo()
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s"}):
            handler({}, None)
            primeras = list(s3.put_calls)
            s3.put_calls.clear()
            handler({}, None)
        self.assertEqual(primeras, s3.put_calls)
        self.assertTrue(all("/hour=" in clave for clave in primeras))

    def test_sku_usa_item_id_cuando_reference_code_vacio(self):
        producto = json.loads(CUERPO_VTEX)
        item = producto[0]["items"][0]
        item.pop("referenceCode")
        item["itemId"] = "10350"
        registros = normalizar_vtex(producto, "plazavea")
        self.assertEqual(registros[0]["sku"], "10350")

    def test_handler_sisap_escribe_staging_mayorista(self):
        _, particion = dia_actual()
        hoy = datetime.now(timezone.utc)
        llave = (f"bronze/sisap-santa_angeles/{particion}/"
                 f"mayorista-{hoy.day:02d}-{hoy.month:02d}-{hoy.year}-"
                 f"{hoy.hour:02d}0000.html")
        s3 = S3Falso([llave], cuerpos={"sisap": CUERPO_SISAP})
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s"}):
            resultado = handler({"llaves": [llave]}, None)
        self.assertGreaterEqual(resultado["validos"], 1)
        self.assertTrue(any("staging_mayorista/" in k
                            for k in s3.put_calls))
        self.assertTrue(any("quarantine/" not in k
                            for k in s3.put_calls))

    def test_handler_con_llaves_del_evento(self):
        s3 = S3Falso([], cuerpo_por_defecto=CUERPO_VTEX)
        llave = s3_de_ejemplo().llaves[0]
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s"}):
            resultado = handler({"llaves": [llave]}, None)
        self.assertGreaterEqual(resultado["validos"], 1)
        self.assertEqual(s3.get_calls, [llave])

    def test_normalizar_sisap_extrae_fechas_de_la_llave(self):
        _, particion = dia_actual()
        hoy = datetime.now(timezone.utc)
        llave = (f"bronze/sisap-santa_angeles/{particion}/"
                 f"mayorista-{hoy.day:02d}-{hoy.month:02d}-{hoy.year}-"
                 f"{hoy.hour:02d}0000.html")
        fecha = None
        import re as re_mod
        coincidencia = re_mod.search(r"mayorista-(\d{2})-(\d{2})-(\d{4})-",
                                     llave)
        fecha = (f"{coincidencia.group(3)}-{coincidencia.group(2)}-"
                 f"{coincidencia.group(1)}")
        registros = normalizar_sisap(CUERPO_SISAP, "santa_angeles", fecha)
        self.assertEqual(registros[0]["producto_sisap"], "Papa")
        self.assertEqual(registros[0]["variedad"], "Papa Blanca")
        self.assertEqual(registros[0]["fecha_dato"], fecha)
        self.assertEqual(registros[0]["precio_min"], 2.8)

    def test_sin_validos_no_registra_freshness(self):
        _, particion = dia_actual()
        llave = f"bronze/vtex-plazavea/{particion}/1.json"
        cuerpo = json.dumps([{
            "productName": "Arroz extra 5 kg",
            "categories": ["/Supermercado/Abarrotes/Cereales/Arroz"],
            "items": [{
                "name": "Bolsa 5 kg",
                "referenceCode": "sku-1",
                "ean": "1",
                "sellers": [{
                    "commertialOffer": {
                        "Price": 0, "ListPrice": 0,
                        "Availablity": "available",
                    }
                }],
            }],
        }]).encode()
        s3 = S3Falso([llave], cuerpos={"vtex": cuerpo})
        puestos = []

        class TablaFalsa:
            def get_item(self, Key):
                return {}

            def query(self, **kwargs):
                pk = kwargs["ExpressionAttributeValues"][":pk"]
                return {"Items": [i for i in puestos if i.get("pk") == pk]}

            def put_item(self, Item):
                puestos.append(Item)

        class DynFalso:
            def Table(self, nombre):
                return TablaFalsa()

        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch("src.silver_lambda.boto3.resource",
                   return_value=DynFalso()), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s",
                                       "DYNAMODB_TABLE": "t"}):
            resultado = handler({"llaves": [llave]}, None)
        self.assertEqual(resultado["validos"], 0)
        self.assertFalse(any(item["pk"].startswith("META#freshness#")
                             for item in puestos))

    def test_con_validos_registra_freshness(self):
        _, particion = dia_actual()
        llave = f"bronze/vtex-plazavea/{particion}/1.json"
        s3 = S3Falso([llave], cuerpo_por_defecto=CUERPO_VTEX)
        puestos = []

        class TablaFalsa:
            def get_item(self, Key):
                return {}

            def query(self, **kwargs):
                pk = kwargs["ExpressionAttributeValues"][":pk"]
                return {"Items": [i for i in puestos if i.get("pk") == pk]}

            def put_item(self, Item):
                puestos.append(Item)

        class DynFalso:
            def Table(self, nombre):
                return TablaFalsa()

        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch("src.silver_lambda.boto3.resource",
                   return_value=DynFalso()), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s",
                                       "DYNAMODB_TABLE": "t"}):
            handler({"llaves": [llave]}, None)
        self.assertTrue(any(item["pk"].startswith("META#freshness#")
                            for item in puestos))


    def test_normalizar_vtex_aplica_categoria_de_la_clase(self):
        producto = {
            "productName": "Arroz extra 5 kg",
            "categories": ["/Supermercado/Abarrotes/Cereales/Arroz"],
            "items": [{
                "name": "Bolsa 5 kg", "referenceCode": "sku-1",
                "ean": "1",
                "sellers": [{"commertialOffer": {
                    "Price": 21.9, "ListPrice": 24.9,
                    "Available": True}}],
            }],
        }
        self.assertEqual(len(normalizar_vtex([producto], "plazavea")), 1)
        producto["categories"] = ["/Frescos/Frutas"]
        self.assertEqual(normalizar_vtex([producto], "plazavea"), [])
        producto["categories"] = ["/Ferreteria/Herramientas"]
        self.assertEqual(normalizar_vtex([producto], "plazavea"), [])
        pan = json.loads(json.dumps(producto))
        pan["productName"] = "Pan frances"
        pan["categories"] = ["/Carnes/Frescos"]
        self.assertEqual(normalizar_vtex([pan], "plazavea"), [])
        producto.pop("categories")
        self.assertEqual(len(normalizar_vtex([producto], "plazavea")), 1)

    def test_registrar_presentacion_consulta_la_clave_compuesta(self):
        class Tabla:
            def __init__(self):
                self.consultas = []
                self.items = []

            def query(self, **kwargs):
                self.consultas.append(kwargs)
                return {"Items": []}

            def put_item(self, Item):
                self.items.append(Item)

        tabla = Tabla()

        class Dyn:
            def Table(self, nombre):
                return tabla

        with patch("src.silver_lambda.boto3.resource", return_value=Dyn()):
            registrar_presentacion(
                {"DYNAMODB_TABLE": "t"},
                [{"sku": "s1", "canonical_food_id": "Arroz grano blanco",
                  "presentacion": "Bolsa 5 kg"}])
        self.assertIn("KeyConditionExpression", tabla.consultas[0])
        self.assertEqual(tabla.consultas[0]["ExpressionAttributeValues"],
                         {":pk": "META#presentacion#s1"})
        self.assertEqual(tabla.items[0]["fecha"],
                         datetime.now(timezone.utc).date().isoformat())

    def test_version_no_tiene_ttl_y_se_escribe_una_vez(self):
        _, particion = dia_actual()
        llave1 = f"bronze/vtex-plazavea/{particion}/1.json"
        llave2 = f"bronze/sisap-15011501/{particion}/mayorista-27-12-2026-1.html"
        s3 = S3Falso([llave1, llave2],
                     cuerpos={"vtex": CUERPO_VTEX, "sisap": CUERPO_SISAP})
        puestos = []

        class TablaFalsa:
            def get_item(self, Key):
                return {}

            def query(self, **kwargs):
                return {"Items": []}

            def put_item(self, Item):
                puestos.append(Item)

        class DynFalso:
            def Table(self, nombre):
                return TablaFalsa()

        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch("src.silver_lambda.boto3.resource",
                   return_value=DynFalso()), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s",
                                       "DYNAMODB_TABLE": "t"}):
            handler({"llaves": [llave1, llave2]}, None)
        versiones = [i for i in puestos if i["pk"] == "META#version"]
        self.assertEqual(len(versiones), 1)
        self.assertNotIn("expires_at", versiones[0])

    def test_historial_con_tipos_mixtos_no_rompe_validar(self):
        base = {
            "canonical_food_id": "Arroz grano blanco",
            "producto_encontrado": "Arroz extra 5 kg",
            "fuente": "VTEX", "tienda": "metro",
            "fecha_ingesta": "2026-12-29T00:00:00+00:00",
            "precio_actual": 20.0, "precio_normal": None,
            "precio_por_kg": 4.0, "precio_por_l": None,
            "tipo_presentacion": "peso", "moneda": "PEN",
            "presentacion": "Bolsa 5 kg", "sku": "1", "ean": None,
            "disponible": True,
        }
        historial = [
            {**base, "precio_por_kg": None, "precio_por_l": None},
            {**base, "precio_por_kg": 27.2222},
        ]
        validos, cuarentena = validar([base], historial=historial)
        self.assertEqual(validos.height, 1)
        self.assertEqual(cuarentena.height, 0)

    def test_unidad_venta_kg_no_divide_precio_por_peso_del_titulo(self):
        producto = json.loads(CUERPO_VTEX)
        producto[0]["productName"] = "Arveja Pack x 250g aprox."
        producto[0]["items"][0]["sellers"][0]["commertialOffer"][
            "Price"] = 12.5
        producto[0]["items"][0]["measurementUnit"] = "kg"
        registros = normalizar_vtex(producto, "plazavea")
        self.assertEqual(len(registros), 1)
        self.assertAlmostEqual(registros[0]["precio_por_kg"], 12.5)

    def test_aceite_en_unidad_kg_no_entra_al_canonico_litro(self):
        producto = json.loads(CUERPO_VTEX)
        producto[0]["productName"] = "Aceite de Girasol Spray 120g"
        producto[0]["categories"] = ["/Abarrotes/Aceites/"]
        registros = normalizar_vtex(producto, "plazavea")
        self.assertTrue(not registros
                        or registros[0]["canonical_food_id"] is None)

    def test_producto_en_conserva_no_entra_por_categoria(self):
        producto = json.loads(CUERPO_VTEX)
        producto[0]["productName"] = "Garbanzos Casa Verde 340g"
        producto[0]["categories"] = ["/Abarrotes/Alimentos en Conserva/Menestras en Conserva/"]
        self.assertEqual(normalizar_vtex(producto, "plazavea"), [])

    def test_pollo_entero_y_pechuga_usan_su_categoria_especifica(self):
        entero = json.loads(CUERPO_VTEX)
        entero[0]["productName"] = "Pollo Entero con Menudencia Metro x kg"
        entero[0]["categories"] = [
            "/Carnes, Aves y Pescados/Aves y Huevos/Pollo Entero/"]
        entero[0]["items"][0]["sellers"][0]["commertialOffer"]["Price"] = 8.2
        registros = normalizar_vtex(entero, "metro")
        self.assertEqual(registros[0]["canonical_food_id"], "Pollo entero")

        pechuga = json.loads(CUERPO_VTEX)
        pechuga[0]["productName"] = "Pechuga Entera de Pollo x kg"
        pechuga[0]["categories"] = [
            "/Carnes, Aves y Pescados/Pollo/Cortes y Filetes de Pollo/"]
        pechuga[0]["items"][0]["sellers"][0]["commertialOffer"]["Price"] = 18.9
        registros = normalizar_vtex(pechuga, "metro")
        self.assertEqual(registros[0]["canonical_food_id"], "Pechuga de pollo")

        suprema_congelada = json.loads(CUERPO_VTEX)
        suprema_congelada[0]["productName"] = "Suprema de Pollo AVINKA Bolsa 4un"
        suprema_congelada[0]["categories"] = [
            "/Congelados/Hamburguesas, Nuggets y Apanados/"]
        self.assertEqual(normalizar_vtex(suprema_congelada, "metro"), [])

    def test_alerta_de_cuarentena_es_una_por_corrida(self):
        _, particion = dia_actual()
        llave1 = f"bronze/vtex-plazavea/{particion}/1.json"
        llave2 = f"bronze/vtex-wong/{particion}/1.json"
        cuerpo = json.dumps([{
            "productName": "Arroz extra 5 kg",
            "categories": ["/Supermercado/Abarrotes/Cereales/Arroz"],
            "items": [{"name": "Bolsa 5 kg", "sellers": [{
                "commertialOffer": {"Price": 0, "ListAvailablity": "available"}}],
                "referenceCode": "sku-1"}],
        }]).encode()
        s3 = S3Falso([llave1, llave2], cuerpo_por_defecto=cuerpo)
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch("src.silver_lambda.publicar_alerta") as alerta, \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s"}):
            resultado = handler({"llaves": [llave1, llave2]}, None)
        self.assertEqual(resultado["cuarentena"], 2)
        self.assertEqual(alerta.call_count, 1)

    def test_vtex_malformado_se_manda_a_cuarentena_sin_abortar(self):
        entrada = [
            {"productName": "Arroz extra 5 kg",
             "categories": ["/Supermercado/Abarrotes/Cereales/Arroz"],
             "items": [{"name": "Bolsa 5 kg", "sellers": [
                 {"commertialOffer": {"Price": "no-numerico"}}]}]},
            {"productName": "Arroz extra 5 kg",
             "categories": ["/Supermercado/Abarrotes/Cereales/Arroz"],
             "items": "no-es-lista"},
            json.loads(CUERPO_VTEX)[0],
        ]
        registros = normalizar_vtex(entrada, "plazavea")
        self.assertEqual(len(registros), 3)
        self.assertEqual(registros[0]["precio_actual"], None)
        self.assertEqual(registros[1]["precio_actual"], None)
        self.assertEqual(registros[2]["precio_actual"], 21.9)
        validos, cuarentena = validar(registros)
        self.assertEqual(validos.height, 1)
        self.assertEqual(cuarentena.height, 2)

    def test_vtex_sin_price_o_listprice_invalido_va_a_cuarentena(self):
        sin_precio = [{"productName": "Arroz extra 5 kg",
                       "items": [{"name": "Bolsa 5 kg", "sellers": [
                           {"commertialOffer": {"Price": None}}]}]}]
        registros = normalizar_vtex(sin_precio, "plazavea")
        self.assertEqual(len(registros), 1)
        self.assertIsNone(registros[0]["precio_actual"])
        listprice_malo = json.loads(CUERPO_VTEX)
        listprice_malo[0]["items"][0]["sellers"][0][
            "commertialOffer"]["ListPrice"] = "abc"
        registros = normalizar_vtex(listprice_malo, "plazavea")
        self.assertEqual(len(registros), 1)
        self.assertIsNone(registros[0]["precio_actual"])
        validos, cuarentena = validar(registros)
        self.assertEqual(validos.height, 0)
        self.assertEqual(cuarentena.height, 1)

    def test_fallo_sns_no_detiene_el_lote(self):
        from src.silver_lambda import publicar_alerta
        with patch("src.silver_lambda.boto3.client") as cliente:
            cliente.return_value.publish.side_effect = RuntimeError("sns caido")
            publicar_alerta({"ALERTS_TOPIC_ARN": "arn:aws:sns:us-east-1:1:t"},
                            "cuarentena", "detalle")

    def test_vtex_sellers_nulo_no_aborta(self):
        entrada = [{"productName": "Arroz extra 5 kg",
                    "items": [{"sellers": [None]}]}]
        registros = normalizar_vtex(entrada, "plazavea")
        self.assertEqual(len(registros), 1)
        self.assertIsNone(registros[0]["precio_actual"])

    def test_disponibilidad_acepta_is_available_vtex_real(self):
        self.assertTrue(es_disponible({"IsAvailable": True,
                                       "AvailableQuantity": 100}))
        self.assertFalse(es_disponible({"IsAvailable": False}))
        self.assertTrue(es_disponible({"AvailableQuantity": 5}))
        self.assertFalse(es_disponible({"AvailableQuantity": 0}))

    def test_disponibilidad_acepta_available_booleano_y_legado(self):
        self.assertTrue(es_disponible({"Available": True}))
        self.assertFalse(es_disponible({"Available": False}))
        self.assertTrue(es_disponible({"Availablity": "available"}))
        self.assertFalse(es_disponible({}))

    def test_handler_omite_respuestas_http_no_exitosas_y_cuerpos_invalidos(self):
        _, particion = dia_actual()
        llave = f"bronze/vtex-plazavea/{particion}/1.json"
        s3 = S3Falso([llave], cuerpo_por_defecto=b"not json",
                     estados={"vtex": "500"})
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s"}):
            resultado = handler({"llaves": [llave]}, None)
        self.assertEqual(resultado["validos"], 0)
        self.assertEqual(s3.get_calls, [])

    def test_handler_historico_no_actualiza_dynamodb(self):
        llave = "bronze/vtex-plazavea/year=2026/month=12/day=20/hour=03/1.json"
        s3 = S3Falso([llave], cuerpo_por_defecto=CUERPO_VTEX)
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch("src.silver_lambda.boto3.resource") as recurso, \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s",
                                       "DYNAMODB_TABLE": "t"}):
            resultado = handler({"llaves": [llave], "historico": True}, None)
        self.assertGreaterEqual(resultado["validos"], 1)
        recurso.assert_not_called()

    def test_handler_registra_freshness_con_fecha_de_particion(self):
        llave = "bronze/vtex-plazavea/year=2026/month=12/day=25/hour=10/1.json"
        s3 = S3Falso([llave], cuerpo_por_defecto=CUERPO_VTEX)
        puestos = []

        class TablaFalsa:
            def get_item(self, Key):
                return {}

            def query(self, **kwargs):
                pk = kwargs["ExpressionAttributeValues"][":pk"]
                return {"Items": [i for i in puestos if i.get("pk") == pk]}

            def put_item(self, Item):
                puestos.append(Item)

        class DynFalso:
            def Table(self, nombre):
                return TablaFalsa()

        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch("src.silver_lambda.boto3.resource",
                   return_value=DynFalso()), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s",
                                       "DYNAMODB_TABLE": "t"}):
            handler({"llaves": [llave]}, None)
        frescura = [i for i in puestos
                    if i["pk"].startswith("META#freshness#")]
        self.assertEqual(frescura[0]["fecha"], "2026-12-25")


if __name__ == "__main__":
    unittest.main()
