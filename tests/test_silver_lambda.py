import io
import json
import unittest
from datetime import timedelta, timezone
from datetime import datetime
from unittest.mock import MagicMock, patch

from src.silver_lambda import handler, llaves_del_dia


class S3Falso:
    def __init__(self, llaves):
        self.llaves = llaves
        self.get_calls = []
        self.put_calls = []

    def get_paginator(self, nombre):
        paginador = MagicMock()
        paginador.paginate.return_value = [
            {"Contents": [{"Key": k} for k in self.llaves]}]
        return paginador

    def get_object(self, Bucket, Key):
        self.get_calls.append(Key)
        cuerpo = json.dumps([{
            "productName": "Arroz extra 5 kg",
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
        return {"Body": io.BytesIO(cuerpo)}

    def put_object(self, Bucket, Key, Body):
        self.put_calls.append(Key)


def s3_de_ejemplo():
    hoy = datetime.now(timezone.utc).date()
    dia = f"year={hoy.year}/month={hoy.month:02d}/day={hoy.day:02d}/"
    ayer = hoy - timedelta(days=1)
    dia_ayer = f"year={ayer.year}/month={ayer.month:02d}/day={ayer.day:02d}/"
    return S3Falso([
        f"bronze/vtex-plazavea/{dia}hora=10/1.json",
        f"bronze/sisap-santa_angeles/{dia_ayer}hora=10/1.json",
    ])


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

    def test_handler_con_llaves_del_evento(self):
        s3 = S3Falso([])
        llave = s3_de_ejemplo().llaves[0]
        with patch("src.silver_lambda.boto3.client", return_value=s3), \
             patch.dict("os.environ", {"BRONZE_BUCKET": "b",
                                       "STAGING_BUCKET": "s"}):
            resultado = handler({"llaves": [llave]}, None)
        self.assertGreaterEqual(resultado["validos"], 1)
        self.assertEqual(s3.get_calls, [llave])


if __name__ == "__main__":
    unittest.main()
