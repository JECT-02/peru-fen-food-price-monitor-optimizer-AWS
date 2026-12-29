import json
import unittest
from datetime import datetime, timezone
from unittest import mock

from botocore.exceptions import ClientError

from src.chat_intake import handler as chat_handler
from src.quota import (
    ALPHA_LIMITE_MENSAJE,
    consumir_mensaje_alpha,
    contador_quota,
    extraer_uso_tokens,
    hash_codigo_alpha,
    liquidar_tokens,
    registrar_uso_tokens,
    reservar_tokens,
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
                    ExpressionAttributeValues=None, ReturnValues=None,
                    ConditionExpression=None, ExpressionAttributeNames=None):
        clave = (Key["pk"], Key.get("fecha", ""))
        item = dict(self.items.get(clave, {}))
        valores = ExpressionAttributeValues or {}
        if ConditionExpression:
            campo_cond = None
            if "generados" in ConditionExpression:
                campo_cond = "generados"
            elif "mensajes" in ConditionExpression:
                campo_cond = "mensajes"
            elif "tokens" in ConditionExpression:
                campo_cond = "tokens"
            if campo_cond and "< :limite" in ConditionExpression:
                if int(item.get(campo_cond, 0)) >= int(valores[":limite"]):
                    raise ClientError(
                        {"Error": {"Code": "ConditionalCheckFailedException"}},
                        "UpdateItem")
            if campo_cond and "tokens <= :tope" in ConditionExpression:
                if int(item.get("tokens", 0)) > int(valores[":tope"]):
                    raise ClientError(
                        {"Error": {"Code": "ConditionalCheckFailedException"}},
                        "UpdateItem")
        for campo in ("generados", "mensajes", "tokens"):
            if campo in (UpdateExpression or ""):
                if (f"SET {campo} = :limite" in (UpdateExpression or "")
                        and ":limite" in valores):
                    item[campo] = int(valores[":limite"])
                elif ":cant" in valores:
                    valor = int(valores[":cant"])
                    item[campo] = int(item.get(campo, 0)) + valor
                elif ":uno" in valores:
                    valor = int(valores[":uno"])
                    item[campo] = int(item.get(campo, 0)) + valor
                elif ":total" in valores:
                    valor = int(valores[":total"])
                    item[campo] = int(item.get(campo, 0)) + valor
                else:
                    valor = int(valores.get(":menos", 0))
                    item[campo] = int(item.get(campo, 0)) + valor
        if ":ttl" in valores:
            item["expires_at"] = valores[":ttl"]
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

    def test_verificar_identificador_anonimo_automatico(self):
        config = {"ALPHA_AUTO": "1"}
        token = "550e8400-e29b-41d4-a716-446655440000"
        revision = verificar_codigo_alpha(config, token)
        self.assertTrue(revision["ok"])
        self.assertEqual(revision["hash"], hash_codigo_alpha(token))
        self.assertFalse(verificar_codigo_alpha(config, "")["ok"])
        self.assertFalse(verificar_codigo_alpha(config, "corto")["ok"])
        self.assertFalse(verificar_codigo_alpha(config, None)["ok"])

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

    def test_contador_quota_no_supera_el_limite(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        self.assertTrue(contador_quota(dynamo, "t", "2026-12-28", 1))
        self.assertFalse(contador_quota(dynamo, "t", "2026-12-28", 1))
        self.assertFalse(contador_quota(dynamo, "t", "2026-12-28", 1))
        self.assertEqual(
            tabla.items[("QUOTA#2026-12-28", "2026-12-28")]["generados"], 1)

    def test_reserva_tokens_limita_antes_de_la_llamada(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        huella = hash_codigo_alpha("ALPHA-TEST-0001")
        config = {"QUOTA_TOKENS_DIARIA": "100", "ALPHA_MAX_TOKENS": "100"}
        fecha = "2026-12-28"
        self.assertEqual(
            reservar_tokens(dynamo, "t", fecha, config, huella, 60), 60)
        self.assertIsNone(
            reservar_tokens(dynamo, "t", fecha, config, huella, 60))
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha}", fecha)]["tokens"], 60)
        self.assertEqual(
            tabla.items[(f"ALPHA#{huella}", "actual")]["tokens"], 60)
        liquidar_tokens(
            dynamo, "t", fecha, config,
            {"input_tokens": 10, "output_tokens": 5}, huella, 60)
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha}", fecha)]["tokens"], 15)
        self.assertEqual(
            tabla.items[(f"ALPHA#{huella}", "actual")]["tokens"], 15)

    def test_handler_reserva_tokens_agotada_no_llama_bedrock(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        bedrock = BedrockFalso()
        fecha_hoy = datetime.now(timezone.utc).date().isoformat()
        tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)] = {"tokens": 50}
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
            "QUOTA_DIARIA": "20",
        }
        cuerpo = {"mensaje": "quiero ahorrar en mi canasta",
                  "estado": {"mensajes": []}}
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.chat_intake.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.chat_intake.boto3.client",
                        return_value=bedrock):
            respuesta = chat_handler({"body": json.dumps(cuerpo)}, None)
        self.assertEqual(respuesta["statusCode"], 429)
        self.assertEqual(bedrock.llamadas, [])
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)]["tokens"], 50)
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)]["generados"], 0)

    def test_planes_alpha_en_limite_de_mensajes(self):
        from src.api_planes import plan
        codigo = "ALPHA-UNO-2026"
        huella = hash_codigo_alpha(codigo)
        tabla = TablaAlphaFalsa()
        tabla.items[(f"ALPHA#{huella}", "actual")] = {"mensajes": 5}
        dynamo = DynamoAlphaFalso(tabla)
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_CODIGOS_HASH": huella,
            "ALPHA_MAX_MENSAJES": "5",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
        }
        cuerpo = {
            "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                        "estatura_cm": 170.0, "actividad": "moderado"},
            "objetivo": {"tipo": "min_costo"},
            "presupuesto_semanal": 200.0,
            "alpha_code": codigo,
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo):
            respuesta = plan(
                {"routeKey": "POST /planes", "body": json.dumps(cuerpo)},
                None)
        self.assertEqual(respuesta["statusCode"], 429)
        self.assertIn("limite", json.loads(respuesta["body"])["error"])

    def test_planes_revierte_cuota_si_falla_el_solver(self):
        from src.api_planes import plan
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        fecha_hoy = datetime.now(timezone.utc).date().isoformat()
        entorno = {
            "DYNAMODB_TABLE": "t",
            "QUOTA_DIARIA": "20",
        }
        cuerpo = {
            "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                        "estatura_cm": 170.0, "actividad": "moderado"},
            "objetivo": {"tipo": "min_costo"},
            "presupuesto_semanal": 200.0,
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.construir_alimentos",
                        side_effect=RuntimeError("fallo")):
            with self.assertRaises(RuntimeError):
                plan({"routeKey": "POST /planes",
                      "body": json.dumps(cuerpo)}, None)
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)]["generados"], 0)

    def test_decimal_de_dynamodb_se_interpreta_como_entero(self):
        from decimal import Decimal
        from src.quota import _token_entero

        class TablaDecimal:
            def __init__(self):
                self.items = {}

            def get_item(self, Key):
                item = self.items.get((Key["pk"], Key.get("fecha", "")))
                return {"Item": item} if item else {}

            def update_item(self, Key, UpdateExpression=None,
                            ExpressionAttributeValues=None,
                            ReturnValues=None, ConditionExpression=None,
                            ExpressionAttributeNames=None):
                key = (Key["pk"], Key.get("fecha", ""))
                item = dict(self.items.get(key, {}))
                valores = ExpressionAttributeValues or {}
                for campo in ("generados", "mensajes", "tokens"):
                    if campo in (UpdateExpression or "") and (
                            "ADD" in (UpdateExpression or "")):
                        valor = int(valores.get(":uno",
                                                valores.get(":cant", 0)))
                        item[campo] = Decimal(
                            int(item.get(campo, 0)) + valor)
                self.items[key] = item
                return {"Attributes": item}

        class Dynamo:
            def __init__(self, tabla):
                self.tabla = tabla

            def Table(self, nombre):
                return self.tabla

        self.assertEqual(_token_entero(Decimal("1")), 1)
        tabla = TablaDecimal()
        dynamo = Dynamo(tabla)
        self.assertTrue(contador_quota(dynamo, "t", "2026-12-28", 1))
        huella = hash_codigo_alpha("ALPHA-UNO")
        self.assertTrue(consumir_mensaje_alpha(
            dynamo, "t", huella, {"ALPHA_MAX_MENSAJES": "5"}))
        fecha = "2026-12-28"
        tabla.items[(f"QUOTA#{fecha}", fecha)] = {"tokens": Decimal("5")}
        self.assertTrue(tokens_globales_disponibles(
            dynamo, "t", fecha, {"QUOTA_TOKENS_DIARIA": "100"}))

    def test_liquidar_tokens_no_supera_el_limite(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        huella = hash_codigo_alpha("ALPHA-TEST-0001")
        config = {"QUOTA_TOKENS_DIARIA": "100", "ALPHA_MAX_TOKENS": "100"}
        fecha = "2026-12-28"
        self.assertEqual(
            reservar_tokens(dynamo, "t", fecha, config, huella, 10), 10)
        liquidar_tokens(
            dynamo, "t", fecha, config,
            {"input_tokens": 100, "output_tokens": 100}, huella, 10)
        self.assertLessEqual(
            tabla.items[(f"QUOTA#{fecha}", fecha)]["tokens"], 100)
        self.assertLessEqual(
            tabla.items[(f"ALPHA#{huella}", "actual")]["tokens"], 100)

    def test_handler_reserva_con_error_revierte_contadores(self):
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        codigo = "ALPHA-UNO-2026"
        huella = hash_codigo_alpha(codigo)
        fecha_hoy = datetime.now(timezone.utc).date().isoformat()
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
             mock.patch("src.chat_intake.reservar_tokens",
                        side_effect=RuntimeError("dynamo caido")):
            with self.assertRaises(RuntimeError):
                chat_handler({"body": json.dumps(cuerpo)}, None)
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)]["generados"], 0)
        self.assertEqual(
            tabla.items[(f"ALPHA#{huella}", "actual")]["mensajes"], 0)

    def test_plan_infactible_revierte_cuota_y_alpha(self):
        from src.api_planes import plan
        codigo = "ALPHA-UNO-2026"
        huella = hash_codigo_alpha(codigo)
        tabla = TablaAlphaFalsa()
        dynamo = DynamoAlphaFalso(tabla)
        fecha_hoy = datetime.now(timezone.utc).date().isoformat()
        entorno = {
            "DYNAMODB_TABLE": "t",
            "ALPHA_CODIGOS_HASH": huella,
            "ALPHA_MAX_MENSAJES": "5",
            "ALPHA_MAX_TOKENS": "100",
            "QUOTA_TOKENS_DIARIA": "100",
            "QUOTA_DIARIA": "20",
        }
        cuerpo = {
            "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                        "estatura_cm": 170.0, "actividad": "moderado"},
            "objetivo": {"tipo": "min_costo"},
            "presupuesto_semanal": 200.0,
            "alpha_code": codigo,
        }
        infactible = {
            "estado": "infactible", "objetivo": "min_costo",
            "costo_alimentos": None, "costo_total": None,
            "alimentos": [], "nutrientes": {}, "margen_abarrote": 2.0,
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[infactible]):
            respuesta = plan(
                {"routeKey": "POST /planes", "body": json.dumps(cuerpo)},
                None)
        self.assertEqual(respuesta["statusCode"], 200)
        self.assertEqual(
            tabla.items[(f"QUOTA#{fecha_hoy}", fecha_hoy)]["generados"], 0)
        self.assertEqual(
            tabla.items[(f"ALPHA#{huella}", "actual")]["mensajes"], 0)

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
            self.assertIn("limite", json.loads(segundo["body"])["error"])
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
