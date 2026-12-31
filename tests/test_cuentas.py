import json
import unittest
from unittest import mock

import src.api_planes as api
from src.cuentas import (
    eliminar_cuenta,
    guardar_perfil,
    guardar_plan,
    leer_perfil,
    leer_plan,
    listar_planes,
    sub_de_evento,
    validar_perfil,
)


class TablaCuentasFalsa:
    def __init__(self):
        self.items = {}
        self.consultas = 0

    def get_item(self, Key):
        item = self.items.get((Key["pk"], Key.get("fecha", "")))
        return {"Item": dict(item)} if item else {}

    def put_item(self, Item):
        self.items[(Item["pk"], Item["fecha"])] = dict(Item)

    def delete_item(self, Key):
        self.items.pop((Key["pk"], Key.get("fecha", "")), None)

    def query(self, KeyConditionExpression=None, ScanIndexForward=True,
              Limit=None, ExpressionAttributeValues=None, **kwargs):
        self.consultas += 1
        pk = None
        for nodo in getattr(KeyConditionExpression, "_values", []):
            if isinstance(nodo, str) and nodo.startswith("PLAN#"):
                pk = nodo
        if pk is None:
            pk = next(
                (clave[0] for clave in self.items
                 if clave[0].startswith("PLAN#")),
                "",
            )
        items = [
            dict(item) for (item_pk, _), item in self.items.items()
            if item_pk == pk
        ]
        items.sort(key=lambda item: item["fecha"], reverse=not ScanIndexForward)
        if Limit is not None:
            items = items[:Limit]
        return {"Items": items}


class DynamoCuentasFalso:
    def __init__(self, tabla):
        self.tabla = tabla

    def Table(self, nombre):
        return self.tabla


PERSONA = {
    "edad": 30, "sexo": "varon", "peso_kg": 70.0,
    "estatura_cm": 170.0, "actividad": "moderado",
}


class PruebasCuentas(unittest.TestCase):
    def test_sub_de_evento_lee_claims_del_autorizador(self):
        evento = {"requestContext": {"authorizer": {"jwt": {
            "claims": {"sub": "sub-123", "email": "a@b.c"}}}}}
        self.assertEqual(sub_de_evento(evento), "sub-123")
        self.assertIsNone(sub_de_evento({}))
        self.assertIsNone(sub_de_evento({"requestContext": {
            "authorizer": {"jwt": {"claims": {}}}}}))

    def test_validar_perfil_sanea_campos(self):
        revision = validar_perfil({
            "persona": PERSONA,
            "alergias": ["mani"],
            "exclusiones": ["cerdo"],
            "dias": 3,
            "nota_menu": "comidas rapidas",
            "nombre": "  Ana   Maria ",
            "campo_extra": "ignorado",
        })
        self.assertEqual(revision["estado"], "valido")
        perfil = revision["perfil"]
        self.assertEqual(perfil["persona"], PERSONA)
        self.assertEqual(perfil["alergias"], ["mani"])
        self.assertEqual(perfil["exclusiones"], ["cerdo"])
        self.assertEqual(perfil["dias"], 3)
        self.assertEqual(perfil["nota_menu"], "comidas rapidas")
        self.assertEqual(perfil["nombre"], "Ana Maria")
        self.assertNotIn("campo_extra", perfil)

    def test_validar_perfil_rechaza_persona_invalida_y_url(self):
        invalido = validar_perfil({"persona": {**PERSONA, "edad": 200}})
        self.assertEqual(invalido["estado"], "invalido")
        revision = validar_perfil({
            "persona": PERSONA,
            "nota_menu": "rapido http://malo.example",
        })
        self.assertEqual(revision["perfil"]["nota_menu"], "")

    def test_perfil_se_guarda_y_lee_por_sub(self):
        tabla = TablaCuentasFalsa()
        perfil = validar_perfil({
            "persona": PERSONA, "alergias": ["mani"], "dias": 7,
            "nota_menu": "sin picante", "nombre": "Ana",
        })["perfil"]
        guardado = guardar_perfil(tabla, "sub-1", perfil)
        self.assertIn("actualizado_en", guardado)
        leido = leer_perfil(tabla, "sub-1")
        self.assertEqual(leido["persona"], PERSONA)
        self.assertEqual(leido["nota_menu"], "sin picante")
        self.assertIsNone(leer_perfil(tabla, "sub-2"))
        self.assertIn(("USER#sub-1", "actual"), tabla.items)

    def test_historial_guarda_resumen_aislado_por_sub(self):
        tabla = TablaCuentasFalsa()
        plan = {
            "estado": "optimo", "objetivo": "min_costo",
            "objetivos": ["min_costo"], "dias": 7,
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "margen_abarrote": 2.0,
            "alimentos": [{"nombre": "Arroz grano blanco", "gramos": 700.0}],
            "nutrientes": {"kcal": 2506.0},
            "menu": {"dias": []},
        }
        primero = guardar_plan(
            tabla, "sub-1", plan, nota_redaccion="sin picante",
            trigger={"persona": PERSONA, "objetivo": {"tipo": "min_costo"}})
        segundo = guardar_plan(tabla, "sub-1", plan)
        guardar_plan(tabla, "sub-2", plan)
        self.assertNotEqual(primero["plan_id"], segundo["plan_id"])
        planes_1 = listar_planes(tabla, "sub-1")
        planes_2 = listar_planes(tabla, "sub-2")
        self.assertEqual(len(planes_1), 2)
        self.assertEqual(len(planes_2), 1)
        self.assertEqual(planes_1[0]["plan_id"], segundo["plan_id"])
        self.assertEqual(planes_1[0]["alimentos"][0]["gramos"], 700.0)
        self.assertNotIn("menu", planes_1[0])
        self.assertTrue(planes_1[0]["disponible"])
        item = tabla.items[("PLAN#sub-1", primero["plan_id"])]
        self.assertIn("resumen_json", item)
        self.assertIn("plan_json", item)
        detalle = leer_plan(tabla, "sub-1", primero["plan_id"])
        self.assertEqual(detalle["plan"]["menu"], {"dias": []})
        self.assertEqual(detalle["nota_redaccion"], "sin picante")
        self.assertEqual(detalle["trigger"]["objetivo"]["tipo"], "min_costo")
        self.assertIsNone(leer_plan(tabla, "sub-2", primero["plan_id"]))
        self.assertIsNone(leer_plan(tabla, "sub-1", "inexistente"))

    def test_eliminar_cuenta_borra_perfil_y_planes_de_su_sub(self):
        tabla = TablaCuentasFalsa()
        perfil = validar_perfil({"persona": PERSONA})["perfil"]
        plan = {"estado": "optimo", "objetivo": "min_costo",
                "alimentos": [], "dias": 7}
        guardar_perfil(tabla, "sub-1", perfil)
        guardar_plan(tabla, "sub-1", plan)
        guardar_plan(tabla, "sub-1", plan)
        guardar_perfil(tabla, "sub-2", perfil)
        guardar_plan(tabla, "sub-2", plan)
        eliminados = eliminar_cuenta(tabla, "sub-1")
        self.assertEqual(eliminados, 2)
        self.assertNotIn(("USER#sub-1", "actual"), tabla.items)
        self.assertFalse(any(pk == "PLAN#sub-1" for pk, _ in tabla.items))
        self.assertIn(("USER#sub-2", "actual"), tabla.items)
        self.assertTrue(any(pk == "PLAN#sub-2" for pk, _ in tabla.items))

    def test_endpoints_de_cuenta_exigen_sesion(self):
        for ruta in ("GET /cuenta/perfil", "PUT /cuenta/perfil",
                     "GET /cuenta/planes", "POST /cuenta/planes",
                     "POST /cuenta/conversacion"):
            with self.subTest(ruta=ruta):
                if ruta == "POST /cuenta/conversacion":
                    from src.chat_intake import handler as chat_handler
                    respuesta = chat_handler(
                        {"routeKey": ruta,
                         "body": json.dumps({"mensaje": "hola",
                                             "estado": {"mensajes": []}})},
                        None)
                else:
                    respuesta = api.handler(
                        {"routeKey": ruta,
                         "body": json.dumps({"persona": PERSONA})}, None)
                self.assertEqual(respuesta["statusCode"], 401)

    def test_endpoints_perfil_guardar_leer_e_historial(self):
        tabla = TablaCuentasFalsa()
        dynamo = DynamoCuentasFalso(tabla)
        evento = {
            "routeKey": "PUT /cuenta/perfil",
            "requestContext": {"authorizer": {"jwt": {
                "claims": {"sub": "sub-1"}}}},
            "body": json.dumps({
                "persona": PERSONA, "alergias": ["mani"],
                "exclusiones": [], "dias": 7,
                "nota_menu": "comidas rapidas", "nombre": "Ana",
            }),
        }
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value={"DYNAMODB_TABLE": "t"}), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo):
            respuesta = api.handler(evento, None)
            self.assertEqual(respuesta["statusCode"], 200)
            cuerpo = json.loads(respuesta["body"])
            self.assertEqual(cuerpo["perfil"]["persona"], PERSONA)
            leido = api.handler(
                {**evento, "routeKey": "GET /cuenta/perfil",
                 "body": None}, None)
            self.assertEqual(leido["statusCode"], 200)
            self.assertEqual(
                json.loads(leido["body"])["perfil"]["nota_menu"],
                "comidas rapidas")
            historial = api.handler(
                {**evento, "routeKey": "GET /cuenta/planes"}, None)
            self.assertEqual(historial["statusCode"], 200)
            self.assertEqual(json.loads(historial["body"])["planes"], [])

    def test_plan_de_cuenta_guarda_historial_sin_alpha(self):
        tabla = TablaCuentasFalsa()
        dynamo = DynamoCuentasFalso(tabla)
        alternativa = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [{"nombre": "Arroz grano blanco", "gramos": 700.0}],
            "nutrientes": {"kcal": 2506.0}, "margen_abarrote": 2.0,
        }
        config = {
            "DYNAMODB_TABLE": "t", "carbohidrato_piso_g_dia": 130.0,
            "grasa_pct_energia_min": 0.2,
            "limites_superiores": {"hierro": 45.0, "calcio": 2500.0,
                                   "vitamina_a": 3000.0,
                                   "vitamina_c": 2000.0},
        }
        evento = {
            "routeKey": "POST /cuenta/planes",
            "requestContext": {"authorizer": {"jwt": {
                "claims": {"sub": "sub-1"}}}},
            "body": json.dumps({
                "persona": PERSONA,
                "objetivo": {"tipo": "min_costo"},
            }),
        }
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=config), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota",
                        return_value=True) as cuota, \
             mock.patch("src.api_planes.verificar_codigo_alpha") as alpha, \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([ALIMENTO_PLAN], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[alternativa]), \
             mock.patch("src.api_planes.recetario_ambiente", return_value=[]), \
             mock.patch("src.api_planes.filtrar_por_ingredientes",
                        return_value=[]), \
             mock.patch("src.api_planes.redactar_menu",
                        return_value={"dias": []}):
            respuesta = api.handler(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)
        cuota.assert_called()
        alpha.assert_not_called()
        self.assertTrue(any(pk == "PLAN#sub-1" for pk, _ in tabla.items))
        self.assertFalse(any(pk.startswith("ALPHA#") for pk, _ in tabla.items))
        planes = listar_planes(tabla, "sub-1")
        self.assertEqual(len(planes), 1)
        self.assertEqual(planes[0]["estado"], "optimo")
        plan_id = planes[0]["plan_id"]
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=config), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo):
            detalle = api.handler(
                {**evento, "routeKey": "GET /cuenta/planes",
                 "queryStringParameters": {"plan_id": plan_id}}, None)
            ajeno = api.handler(
                {**evento, "routeKey": "GET /cuenta/planes",
                 "requestContext": {"authorizer": {"jwt": {
                     "claims": {"sub": "sub-2"}}}},
                 "queryStringParameters": {"plan_id": plan_id}}, None)
        self.assertEqual(detalle["statusCode"], 200)
        cuerpo_detalle = json.loads(detalle["body"])
        self.assertEqual(cuerpo_detalle["plan"]["estado"], "optimo")
        self.assertEqual(cuerpo_detalle["trigger"]["persona"], PERSONA)
        self.assertEqual(ajeno["statusCode"], 404)


ALIMENTO_PLAN = {
    "id": 1, "nombre": "Arroz grano blanco", "grupo": "Cereales",
    "precio_por_gramo": 0.0045, "desperdicio": 0.0,
    "m_gramos": 50.0, "M_gramos": 3500.0,
    "nutrientes": {"kcal": 358.0, "proteina": 7.8, "grasa": 0.7,
                   "carbohidrato": 77.6, "hierro": 3.6, "calcio": 6.0,
                   "vitamina_a": 0.0, "vitamina_c": 0.9},
}


if __name__ == "__main__":
    unittest.main()
