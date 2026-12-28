import json
import unittest
from datetime import datetime, timezone
from unittest import mock

from src.chat_intake import handler as chat_handler
from src.quota import (
    ALPHA_LIMITE_MENSAJE,
    consumir_mensaje_alpha,
    extraer_uso_tokens,
    hash_codigo_alpha,
    registrar_uso_tokens,
    tokens_alpha_disponibles,
    tokens_globales_disponibles,
    verificar_codigo_alpha,
)


class TablaAlphaFalsa:
    def __init__(self):
        self.items = {}

    def get_item(self, Key):
        item = self.items.get((Key["pk"], Key.get("fecha", "")))
        return {"Item": item} if item else {}

    def update_item(self, Key, UpdateExpression=None,
                    ExpressionAttributeValues=None, ReturnValues=None):
        clave = (Key["pk"], Key.get("fecha", ""))
        item = dict(self.items.get(clave, {}))
        for campo in ("generados", "mensajes", "tokens"):
            if campo in (UpdateExpression or ""):
                valores = ExpressionAttributeValues or {}
                if ":uno" in valores:
                    valor = int(valores[":uno"])
                elif ":total" in valores:
                    valor = int(valores[":total"])
                else:
                    valor = int(valores.get(":menos", 0))
                item[campo] = int(item.get(campo, 0)) + valor
        if ":ttl" in (ExpressionAttributeValues or {}):
            item["expires_at"] = ExpressionAttributeValues[":ttl"]
        self.items[clave] = item
        return {"Attributes": item}


class DynamoAlphaFalso:
    def __init__(self, tabla):
        self.tabla = tabla

    def Table(self, nombre):
        return self.tabla


class CuerpoFalso:
    def __init__(self, datos):
        self.datos = datos

    def read(self):
        return json.dumps(self.datos).encode()


class BedrockFalso:
    def __init__(self):
        self.llamadas = []

    def invoke_model(self, **kwargs):
        cuerpo = json.loads(kwargs["body"])
        self.llamadas.append(cuerpo)
        mensaje = json.dumps({"mensaje": "Listo, revisa tus datos.",
                              "trigger": None})
        return {"body": CuerpoFalso({
            "choices": [{"message": {"content": mensaje}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        })}


class PruebasAlpha(unittest.TestCase):
    def test_verificar_codigo_alpha(self):
        codigo = "ALPHA-TEST-0001"
        config = {"ALPHA_CODIGOS_HASH": hash_codigo_alpha(codigo)}
        self.assertEqual(
            verificar_codigo_alpha(config, codigo)["hash"],
            hash_codigo_alpha(codigo))
        self.assertFalse(verificar_codigo_alpha(config, "")["ok"])
        self.assertFalse(verificar_codigo_alpha(config, "OTRO")["ok"])
        self.assertFalse(verificar_codigo_alpha(config, None)["ok"])
        self.assertTrue(verificar_codigo_alpha({}, None)["ok"])

    def test_limites_y_tokens_alpha(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        huella = hash_codigo_alpha("ALPHA-TEST-0001")
        config = {"ALPHA_MAX_MENSAJES": "2", "ALPHA_MAX_TOKENS": "20"}
        self.assertTrue(consumir_mensaje_alpha(dynamo, "t", huella, config))
        self.assertTrue(consumir_mensaje_alpha(dynamo, "t", huella, config))
        self.assertFalse(consumir_mensaje_alpha(dynamo, "t", huella, config))
        self.assertFalse(consumir_mensaje_alpha(dynamo, "t", huella, config))
        self.assertEqual(tabla.items[(f"ALPHA#{huella}", "actual")]["mensajes"],
                         2)
        self.assertTrue(tokens_alpha_disponibles(dynamo, "t", huella, config))
        registrar_uso_tokens(
            dynamo, "t", "2026-12-28",
            {"QUOTA_TOKENS_DIARIA": "100", "ALPHA_MAX_TOKENS": "20"},
            {"input_tokens": 10, "output_tokens": 5}, huella)
        self.assertTrue(tokens_alpha_disponibles(dynamo, "t", huella, config))
        registrar_uso_tokens(
            dynamo, "t", "2026-12-28", {"QUOTA_TOKENS_DIARIA": "100"},
            {"input_tokens": 10, "output_tokens": 5}, huella)
        self.assertFalse(tokens_alpha_disponibles(dynamo, "t", huella, config))
        self.assertEqual(tabla.items[(f"ALPHA#{huella}", "actual")]["tokens"],
                         30)
        self.assertFalse(tokens_globales_disponibles(
            dynamo, "t", "2026-12-28", {"QUOTA_TOKENS_DIARIA": "20"}))

    def test_extraer_uso_tokens_variantes(self):
        self.assertEqual(
            extraer_uso_tokens({"usage": {
                "prompt_tokens": 3, "completion_tokens": 4}}),
            {"input_tokens": 3, "output_tokens": 4})
        self.assertEqual(
            extraer_uso_tokens({"usage": {
                "inputTokens": 5, "outputTokens": 6}}),
            {"input_tokens": 5, "output_tokens": 6})
        self.assertEqual(
            extraer_uso_tokens({"usage": {
                "input_tokens": "10", "output_tokens": 2.0}}),
            {"input_tokens": 10, "output_tokens": 2})
        self.assertEqual(
            extraer_uso_tokens({"usage": {
                "input_tokens": float("inf"),
                "output_tokens": float("nan")}}),
            {"input_tokens": 0, "output_tokens": 0})
        self.assertEqual(extraer_uso_tokens({}),
                         {"input_tokens": 0, "output_tokens": 0})

    def test_handler_alpha_nombre_transitorio_y_limite(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        bedrock = BedrockFalso()
        codigo = "ALPHA-UNO-2026"
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_CODIGOS_HASH": hash_codigo_alpha(codigo),
            "ALPHA_MAX_MENSAJES": "1",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
            "QUOTA_DIARIA": "20",
        }
        cuerpo = {
            "mensaje": "Tengo 30 anos, peso 70 kg, quiero ahorrar en mi canasta",
            "estado": {"mensajes": []},
            "alpha_code": codigo,
            "nombre": "Ana",
            "apellido": "Quispe",
        }

        def pedir(datos):
            return chat_handler(
                {"body": json.dumps(datos)}, None)

        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.chat_intake.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.chat_intake.boto3.client",
                        return_value=bedrock):
            respuesta = pedir(cuerpo)
            cuerpo_respuesta = json.loads(respuesta["body"])
            self.assertEqual(respuesta["statusCode"], 200)
            contenido = bedrock.llamadas[0]["messages"][-1]["content"]
            self.assertIn("Ana Quispe", contenido)
            self.assertNotIn("Ana", json.dumps(cuerpo_respuesta["estado"]))
            huella = hash_codigo_alpha(codigo)
            self.assertEqual(
                tabla.items[(f"ALPHA#{huella}", "actual")]["mensajes"], 1)
            self.assertEqual(
                tabla.items[(f"ALPHA#{huella}", "actual")]["tokens"], 15)
            fecha_hoy = datetime.now(timezone.utc).date().isoformat()
            self.assertEqual(
                tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)]["tokens"], 15)
            segundo = pedir({**cuerpo,
                             "mensaje": "Quiero ahorrar en mi canasta"})
            self.assertEqual(segundo["statusCode"], 429)
            self.assertIn("alpha", json.loads(segundo["body"])["error"])
            self.assertEqual(len(bedrock.llamadas), 1)

    def test_cupo_diario_no_consume_mensaje_alpha(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        bedrock = BedrockFalso()
        codigo = "ALPHA-UNO-2026"
        huella = hash_codigo_alpha(codigo)
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_CODIGOS_HASH": huella,
            "ALPHA_MAX_MENSAJES": "5",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
            "QUOTA_DIARIA": "0",
        }
        cuerpo = {
            "mensaje": "quiero ahorrar en mi canasta",
            "estado": {"mensajes": []},
            "alpha_code": codigo,
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.chat_intake.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.chat_intake.boto3.client",
                        return_value=bedrock):
            respuesta = chat_handler({"body": json.dumps(cuerpo)}, None)
        self.assertEqual(respuesta["statusCode"], 429)
        self.assertNotIn((f"ALPHA#{huella}", "actual"), tabla.items)
        self.assertEqual(bedrock.llamadas, [])

    def test_fallo_bedrock_devuelve_mensaje_alpha(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        codigo = "ALPHA-UNO-2026"
        huella = hash_codigo_alpha(codigo)
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_CODIGOS_HASH": huella,
            "ALPHA_MAX_MENSAJES": "5",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
            "QUOTA_DIARIA": "20",
        }

        class BedrockFalla(BedrockFalso):
            def invoke_model(self, **kwargs):
                raise RuntimeError("fallo de red")

        cuerpo = {
            "mensaje": "quiero ahorrar en mi canasta",
            "estado": {"mensajes": []},
            "alpha_code": codigo,
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.chat_intake.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.chat_intake.boto3.client",
                        return_value=BedrockFalla()):
            with self.assertRaises(RuntimeError):
                chat_handler({"body": json.dumps(cuerpo)}, None)
        self.assertEqual(
            tabla.items[(f"ALPHA#{huella}", "actual")]["mensajes"], 0)

    def test_limite_alpha_no_consume_cupo_global(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        bedrock = BedrockFalso()
        codigo = "ALPHA-UNO-2026"
        huella = hash_codigo_alpha(codigo)
        tabla.items[(f"ALPHA#{huella}", "actual")] = {"mensajes": 5}
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_CODIGOS_HASH": huella,
            "ALPHA_MAX_MENSAJES": "5",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
            "QUOTA_DIARIA": "20",
        }
        cuerpo = {
            "mensaje": "quiero ahorrar en mi canasta",
            "estado": {"mensajes": []},
            "alpha_code": codigo,
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.chat_intake.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.chat_intake.boto3.client",
                        return_value=bedrock):
            respuesta = chat_handler({"body": json.dumps(cuerpo)}, None)
        self.assertEqual(respuesta["statusCode"], 429)
        self.assertEqual(bedrock.llamadas, [])
        self.assertFalse(any(
            clave[0].startswith("QUOTA#") for clave in tabla.items))

    def test_fallo_bedrock_revierte_cupo_global(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        codigo = "ALPHA-UNO-2026"
        huella = hash_codigo_alpha(codigo)
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_CODIGOS_HASH": huella,
            "ALPHA_MAX_MENSAJES": "5",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
            "QUOTA_DIARIA": "20",
        }

        class BedrockFalla(BedrockFalso):
            def invoke_model(self, **kwargs):
                raise RuntimeError("fallo de red")

        cuerpo = {
            "mensaje": "quiero ahorrar en mi canasta",
            "estado": {"mensajes": []},
            "alpha_code": codigo,
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.chat_intake.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.chat_intake.boto3.client",
                        return_value=BedrockFalla()):
            with self.assertRaises(RuntimeError):
                chat_handler({"body": json.dumps(cuerpo)}, None)
        fecha_hoy = datetime.now(timezone.utc).date().isoformat()
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)]["generados"], 0)
        self.assertEqual(
            tabla.items[(f"ALPHA#{huella}", "actual")]["mensajes"], 0)

    def test_contadores_de_tokens_corruptos_no_rompen(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        huella = hash_codigo_alpha("ALPHA-UNO-2026")
        fecha = "2026-12-28"
        for valor in ("N/A", -5):
            with self.subTest(valor=valor):
                tabla.items[(f"QUOTA#{fecha}", fecha)] = {"tokens": valor}
                tabla.items[(f"ALPHA#{huella}", "actual")] = {"tokens": valor}
                self.assertFalse(tokens_globales_disponibles(
                    dynamo, "t", fecha, {"QUOTA_TOKENS_DIARIA": "100"}))
                self.assertFalse(tokens_alpha_disponibles(
                    dynamo, "t", huella, {"ALPHA_MAX_TOKENS": "100"}))

    def test_extraer_uso_tokens_corruptos(self):
        self.assertEqual(
            extraer_uso_tokens({"usage": {"input_tokens": "N/A"}}),
            {"input_tokens": 0, "output_tokens": 0})

    def test_alpha_no_oculta_entrada_invalida(self):
        codigo = "ALPHA-UNO-2026"
        entorno = {"DYNAMODB_TABLE": "t",
                   "ALPHA_CODIGOS_HASH": hash_codigo_alpha(codigo)}
        cuerpo = {"mensaje": "   ", "estado": {"mensajes": []}}
        with mock.patch.dict("os.environ", entorno, clear=False):
            respuesta = chat_handler({"body": json.dumps(cuerpo)}, None)
        self.assertEqual(respuesta["statusCode"], 200)
        self.assertTrue(json.loads(respuesta["body"])["rechazado"])
        from src.api_planes import plan
        with mock.patch.dict("os.environ", entorno, clear=False):
            respuesta_plan = plan(
                {"routeKey": "POST /planes", "body": json.dumps({})}, None)
        self.assertEqual(respuesta_plan["statusCode"], 400)

    def test_handler_rechaza_codigo_alpha_ausente_o_invalido(self):
        codigo = "ALPHA-UNO-2026"
        entorno = {"DYNAMODB_TABLE": "t",
                   "ALPHA_CODIGOS_HASH": hash_codigo_alpha(codigo)}
        base = {"mensaje": "quiero ahorrar en mi canasta",
                "estado": {"mensajes": []}}
        with mock.patch.dict("os.environ", entorno, clear=False):
            for datos, motivo in ((base, "requerido"),
                                  ({**base, "alpha_code": "MALO"}, "invalido")):
                respuesta = chat_handler({"body": json.dumps(datos)}, None)
                self.assertEqual(respuesta["statusCode"], 403)
                self.assertIn(motivo, json.loads(respuesta["body"])["error"])


if __name__ == "__main__":
    unittest.main()
