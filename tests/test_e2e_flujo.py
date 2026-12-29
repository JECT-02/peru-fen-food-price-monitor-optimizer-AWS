import io
import json
import unittest
from datetime import datetime, timezone
from unittest import mock

import src.api_planes as api
import src.chat_intake as chat

TRIGGER = {
    "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                "estatura_cm": 170.0, "actividad": "moderado"},
    "objetivo": {"tipo": "min_costo"},
    "presupuesto_semanal": 150.0,
    "dias": 7,
}

MENSAJE = ("Tengo 30 anos, peso 70 kg, mido 170 cm, actividad moderada, "
           "quiero ahorrar en mi dieta semanal")


class TablaMemoria:
    def __init__(self, precios):
        self.items = {}
        self.precios = precios
        self.hoy = datetime.now(timezone.utc).date().isoformat()

    def query(self, KeyConditionExpression=None, ExpressionAttributeValues=None,
              ScanIndexForward=True, Limit=None, **kwargs):
        pk = ExpressionAttributeValues[":pk"]
        if pk.startswith("PRICE#"):
            alimento = pk.split("#", 1)[1]
            if alimento in self.precios:
                return {"Items": [{
                    "pk": pk, "fecha": self.hoy,
                    "precio_min": str(self.precios[alimento]),
                    "precio_max": str(self.precios[alimento]),
                    "precio_mediana": str(self.precios[alimento]),
                    "fuente": "plazavea",
                }]}
            return {"Items": []}
        if pk.startswith("HIST#"):
            return {"Items": []}
        return {"Items": [item for (item_pk, _), item in self.items.items()
                          if item_pk == pk][:Limit or 1]}

    def get_item(self, Key):
        item = self.items.get((Key["pk"], Key.get("fecha", "")))
        return {"Item": item} if item else {}

    def put_item(self, Item):
        self.items[(Item["pk"], Item["fecha"])] = dict(Item)

    def update_item(self, Key, UpdateExpression=None,
                    ExpressionAttributeValues=None, ReturnValues=None,
                    ConditionExpression=None, ExpressionAttributeNames=None):
        clave = (Key["pk"], Key["fecha"])
        valores = ExpressionAttributeValues or {}
        item = dict(self.items.get(clave, {"generados": 0}))
        for campo in ("generados", "mensajes", "tokens"):
            if campo in (UpdateExpression or ""):
                if ":cant" in valores:
                    cambio = int(valores[":cant"])
                elif ":uno" in valores:
                    cambio = int(valores[":uno"])
                elif ":total" in valores:
                    cambio = int(valores[":total"])
                else:
                    cambio = int(valores.get(":menos", 0))
                item[campo] = int(item.get(campo, 0)) + cambio
        if ":ttl" in valores:
            item["expires_at"] = valores[":ttl"]
        self.items[clave] = item
        return {"Attributes": item}


class DynamoFalso:
    def __init__(self, tabla):
        self.tabla = tabla

    def Table(self, nombre):
        return self.tabla


class BedrockFalso:
    def __init__(self):
        self.mensajes_bedrock = 0

    def invoke_model(self, modelId, body, **kwargs):
        self.mensajes_bedrock += 1
        datos = json.loads(body)
        mensajes = datos["messages"]
        sistema = mensajes[0]["content"]
        if "planificador de canasta" in sistema:
            texto = json.dumps({"mensaje": "Listo, revisa tus datos.",
                                "trigger": TRIGGER})
        else:
            contenido = json.loads(mensajes[-1]["content"])
            canasta = contenido["canasta"]
            dias = int(canasta.get("dias", 7))
            dias_menu = []
            for indice in range(dias):
                ingredientes = {}
                for alimento in canasta["alimentos"]:
                    total = float(alimento["gramos"])
                    if indice < dias - 1:
                        cantidad = total / dias
                    else:
                        cantidad = total - (total / dias) * (dias - 1)
                    ingredientes[alimento["nombre"]] = cantidad
                dias_menu.append({"comidas": [{
                    "nombre": f"Menu dia {indice + 1}",
                    "ingredientes": ingredientes,
                    "pasos": ["Cocinar y servir"],
                }]})
            texto = json.dumps({"dias": dias_menu})
        return {"body": io.BytesIO(json.dumps(
            {"choices": [{"message": {"content": texto}}]}).encode())}


class PruebasFlujoEndToEnd(unittest.TestCase):
    def test_conversacion_plan_cache_y_precios(self):
        catalogo = json.loads(
            api.resolver_ruta_datos("catalogo_nutricional.json").read_text(
                encoding="utf-8"))
        precios = {a["nombre"]: 6.0 for a in catalogo["alimentos"]}
        tabla = TablaMemoria(precios)
        dynamo = DynamoFalso(tabla)
        bedrock = BedrockFalso()
        entorno = {
            "DYNAMODB_TABLE": "t",
            "BEDROCK_MODEL_ID": "deepseek.v3.2",
            "MARGEN_ABARROTE": "10",
            "QUOTA_DIARIA": "200",
            "MGA_K": "1",
            "MGA_DELTA": "0.10",
        }
        with mock.patch.dict("os.environ", entorno, clear=False), \
             mock.patch("src.chat_intake.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.chat_intake.boto3.client",
                        return_value=bedrock), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.boto3.client",
                        return_value=bedrock):
            respuesta_chat = chat.handler(
                {"body": json.dumps({"mensaje": MENSAJE,
                                     "estado": {"mensajes": []}})}, None)
            cuerpo_chat = json.loads(respuesta_chat["body"])
            self.assertEqual(respuesta_chat["statusCode"], 200)
            self.assertEqual(cuerpo_chat["revision"]["estado"], "valido")
            trigger = cuerpo_chat["trigger"]
            self.assertIsNotNone(trigger)

            evento_plan = {"routeKey": "POST /planes",
                           "body": json.dumps(trigger)}
            respuesta_plan = api.handler(evento_plan, None)
            cuerpo_plan = json.loads(respuesta_plan["body"])
            self.assertEqual(respuesta_plan["statusCode"], 200)
            self.assertTrue(cuerpo_plan["estado"].startswith("optimo"),
                            cuerpo_plan.get("mensaje"))
            self.assertGreater(len(cuerpo_plan["alimentos"]), 0)
            self.assertTrue(cuerpo_plan["menu"]["dias"])
            items_con_cache = sum(
                1 for pk, _ in tabla.items if pk.startswith("CACHE#"))
            self.assertEqual(items_con_cache, 1)

            respuesta_cache = api.handler(evento_plan, None)
            self.assertEqual(respuesta_cache["statusCode"], 200)
            self.assertEqual(json.loads(respuesta_cache["body"])["estado"],
                             cuerpo_plan["estado"])
            items_con_cache = sum(
                1 for pk, _ in tabla.items if pk.startswith("CACHE#"))
            self.assertEqual(items_con_cache, 1)

            respuesta_precios = api.handler(
                {"routeKey": "GET /precios"}, None)
            self.assertEqual(respuesta_precios["statusCode"], 200)
            cuerpo_precios = json.loads(respuesta_precios["body"])
            self.assertEqual(len(cuerpo_precios["precios"]), 73)


if __name__ == "__main__":
    unittest.main()
