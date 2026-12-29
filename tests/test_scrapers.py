import json
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import src.scraper_sisap as sisap
import src.scraper_vtex as vtex

LIMA = ZoneInfo("America/Lima")

CONFIG_SISAP = {
    "BRONZE_BUCKET": "bronze",
    "SISAP_MERCADOS": "15011501",
    "SISAP_URL": "http://ejemplo/sisap",
    "INGESTA_REINTENTOS": "1",
    "INGESTA_TIMEOUT": "5",
    "INGESTA_USER_AGENT": "agente",
    "INGESTA_JITTER_MIN": "0",
    "INGESTA_JITTER_MAX": "0",
    "ALERTS_TOPIC_ARN": "arn:aws:sns:us-east-1:1:alertas",
}

CONFIG_VTEX = {
    "BRONZE_BUCKET": "bronze",
    "INGESTA_TIENDAS": "plazavea",
    "INGESTA_RESULTADOS": "50",
    "INGESTA_REINTENTOS": "1",
    "INGESTA_TIMEOUT": "5",
    "INGESTA_USER_AGENT": "agente",
    "INGESTA_JITTER_MIN": "0",
    "INGESTA_JITTER_MAX": "0",
    "INGESTA_LOTE": "50",
    "INGESTA_URL_PLAZAVEA": "https://ejemplo",
    "ALERTS_TOPIC_ARN": "arn:aws:sns:us-east-1:1:alertas",
}


class S3Falso:
    def __init__(self):
        self.puestos = []

    def put_object(self, **kwargs):
        self.puestos.append(kwargs)


class SnsFalso:
    def __init__(self):
        self.mensajes = []

    def publish(self, **kwargs):
        self.mensajes.append(kwargs)


class RespuestaFalsa:
    def __init__(self, status_code=200, texto="", datos=None):
        self.status_code = status_code
        self.text = texto
        self.content = texto.encode() if isinstance(texto, str) else texto
        self._datos = datos

    def json(self):
        if self._datos is not None:
            return self._datos
        return json.loads(self.content)


class ClienteSisapFalso:
    def __init__(self, respuesta):
        self.respuesta = respuesta

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, *args, **kwargs):
        return self.respuesta


class ClienteVtexFalso:
    def __init__(self, respuesta):
        self.respuesta = respuesta

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, *args, **kwargs):
        return self.respuesta


def clientes_falsos(s3, sns):
    def cliente(servicio, *args, **kwargs):
        if servicio == "s3":
            return s3
        if servicio == "sns":
            return sns
        raise AssertionError(servicio)
    return cliente


class PruebasFechaSisap(unittest.TestCase):
    def test_manana_consulta_ayer_y_tarde_consulta_hoy(self):
        manana = datetime(2026, 12, 27, 5, 0, tzinfo=LIMA)
        tarde = datetime(2026, 12, 27, 21, 0, tzinfo=LIMA)
        self.assertEqual(sisap.fecha_objetivo(manana), "26/12/2026")
        self.assertEqual(sisap.fecha_objetivo(tarde), "27/12/2026")


class PruebasScrapers(unittest.TestCase):
    def test_sisap_guarda_bronze_en_esquema_inesperado_y_agrega_alerta(self):
        s3 = S3Falso()
        sns = SnsFalso()
        respuesta = RespuestaFalsa(
            texto="<table><tr class=encabezado><td>Producto</td></tr></table>")
        with mock.patch.object(sisap, "boto3") as aws, \
             mock.patch.object(sisap.httpx, "Client",
                               return_value=ClienteSisapFalso(respuesta)), \
             mock.patch.object(sisap, "time") as tiempo:
            aws.client.side_effect = clientes_falsos(s3, sns)
            resumen = sisap.procesar(CONFIG_SISAP)
            tiempo.sleep.assert_not_called()
        self.assertEqual(len(s3.puestos), 1)
        self.assertEqual(resumen["escritos"], 1)
        self.assertEqual(resumen["descartados"], 1)
        self.assertEqual(len(sns.mensajes), 1)
        self.assertIn("esquema_inesperado",
                      json.loads(sns.mensajes[0]["Message"])[
                          "detalles_descartes"][0]["motivo"])

    def test_vtex_guarda_bronze_en_sin_resultados_y_agrega_alerta(self):
        s3 = S3Falso()
        sns = SnsFalso()
        respuesta = RespuestaFalsa(datos=[])
        with mock.patch.object(vtex, "TERMINOS", {"Arroz": "arroz"}), \
             mock.patch.object(vtex, "boto3") as aws, \
             mock.patch.object(vtex.httpx, "Client",
                               return_value=ClienteVtexFalso(respuesta)), \
             mock.patch.object(vtex, "time"):
            aws.client.side_effect = clientes_falsos(s3, sns)
            resumen = vtex.procesar(CONFIG_VTEX)
        self.assertEqual(len(s3.puestos), 1)
        self.assertEqual(resumen["escritos"], 1)
        self.assertEqual(resumen["descartados"], 1)
        self.assertEqual(len(sns.mensajes), 1)
        self.assertIn("sin_resultados",
                      json.loads(sns.mensajes[0]["Message"])[
                          "detalles_descartes"][0]["motivo"])

    def test_vtex_no_alerta_si_solo_algunas_consultas_estan_vacias(self):
        s3 = S3Falso()
        sns = SnsFalso()
        respuestas = {
            "arroz": RespuestaFalsa(datos=[{
                "productName": "Arroz extra 5 kg",
                "items": [{"name": "Bolsa 5 kg", "sellers": [{
                    "commertialOffer": {"Price": 20.0,
                                        "Available": True}}]}]}]),
            "tarhui": RespuestaFalsa(datos=[]),
        }

        class Cliente:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def get(self, url, headers=None, **kwargs):
                for clave, respuesta in respuestas.items():
                    if clave in url:
                        return respuesta
                return respuestas["arroz"]

        with mock.patch.object(vtex, "TERMINOS",
                               {"Arroz": "arroz", "Tarhui": "tarhui"}), \
             mock.patch.object(vtex, "construir_url",
                               side_effect=lambda base, termino, n:
                               f"{base}/{termino}"), \
             mock.patch.object(vtex, "boto3") as aws, \
             mock.patch.object(vtex.httpx, "Client", return_value=Cliente()), \
             mock.patch.object(vtex, "time"):
            aws.client.side_effect = clientes_falsos(s3, sns)
            resumen = vtex.procesar(CONFIG_VTEX)
        self.assertEqual(resumen["descartados"], 1)
        self.assertEqual(len(sns.mensajes), 0)

    def test_vtex_descarta_respuesta_json_que_no_es_lista(self):
        s3 = S3Falso()
        sns = SnsFalso()
        respuesta = RespuestaFalsa(datos={"error": "mantenimiento"})
        with mock.patch.object(vtex, "TERMINOS", {"Arroz": "arroz"}), \
             mock.patch.object(vtex, "boto3") as aws, \
             mock.patch.object(vtex.httpx, "Client",
                               return_value=ClienteVtexFalso(respuesta)), \
             mock.patch.object(vtex, "time"):
            aws.client.side_effect = clientes_falsos(s3, sns)
            resumen = vtex.procesar(CONFIG_VTEX)
        self.assertEqual(resumen["descartados"], 1)
        self.assertEqual(len(s3.puestos), 1)
        self.assertEqual(len(sns.mensajes), 1)
        self.assertIn("esquema_inesperado",
                      json.loads(sns.mensajes[0]["Message"])[
                          "detalles_descartes"][0]["motivo"])

    def test_vtex_procesa_solo_la_tienda_del_evento(self):
        s3 = S3Falso()
        sns = SnsFalso()
        respuesta = RespuestaFalsa(datos=[{
            "productName": "Arroz extra 5 kg",
            "categories": ["/Supermercado/Abarrotes/Cereales/Arroz"],
            "items": [{"name": "Bolsa 5 kg", "referenceCode": "sku-1",
                       "ean": "1",
                       "sellers": [{"commertialOffer": {
                           "Price": 21.9, "ListPrice": 24.9,
                           "Available": True}}]}]}])
        config = {**CONFIG_VTEX, "INGESTA_TIENDAS": "plazavea,metro"}
        llamadas = []

        class Cliente:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def get(self, url, **kwargs):
                llamadas.append(url)
                return respuesta

        with mock.patch.object(vtex, "TERMINOS", {"Arroz": "arroz"}), \
             mock.patch.object(vtex, "boto3") as aws, \
             mock.patch.object(vtex.httpx, "Client", return_value=Cliente()), \
             mock.patch.object(vtex, "time"):
            aws.client.side_effect = clientes_falsos(s3, sns)
            vtex.procesar(config, tienda="plazavea")
        self.assertEqual(len(llamadas), 1)
        self.assertIn("vtex-plazavea", s3.puestos[0]["Key"])

    def test_vtex_interrumpe_si_no_hay_tiempo_de_lambda(self):
        s3 = S3Falso()
        sns = SnsFalso()
        contexto = mock.MagicMock()
        contexto.get_remaining_time_in_millis.return_value = 1000
        with mock.patch.object(vtex, "TERMINOS",
                               {"Arroz": "arroz", "Papa": "papa"}), \
             mock.patch.object(vtex, "boto3") as aws, \
             mock.patch.object(vtex.httpx, "Client") as cliente:
            aws.client.side_effect = clientes_falsos(s3, sns)
            resumen = vtex.procesar(CONFIG_VTEX, contexto)
        cliente.return_value.__enter__.return_value.get.assert_not_called()
        self.assertEqual(resumen["interrumpidos"], 2)
        self.assertEqual(len(s3.puestos), 0)
        self.assertEqual(len(sns.mensajes), 1)


if __name__ == "__main__":
    unittest.main()
