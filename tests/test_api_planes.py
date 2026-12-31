import json
import math
import unittest
from datetime import date
from unittest import mock
from unittest.mock import patch

import src.api_planes as api
from src.api_planes import (
    construir_alimentos,
    derivar_pisos_y_techos,
    escala_temporal,
    historia,
    ids_excluidos,
    leer_historia,
    metas_semanales,
    llamar_bedrock,
    plan,
    requerimientos_semanales,
)
from src.cache_planes import (
    FACTOR_BUCKET,
    banda_segura,
    bucket,
    clave_plan,
)

CONFIG = {
    "carbohidrato_piso_g_dia": 130.0,
    "grasa_pct_energia_min": 0.2,
    "limites_superiores": {"hierro": 45.0, "calcio": 2500.0,
                           "vitamina_a": 3000.0, "vitamina_c": 2000.0},
}

CATALOGO = [
    {"id": 1, "nombre": "Arroz grano blanco", "grupo": "Cereales y derivados",
     "nutrientes": {"kcal": 358.0, "proteina": 7.8, "grasa": 0.7,
                    "carbohidrato": 77.6, "hierro": 3.6, "calcio": 6.0,
                    "vitamina_a": 0.0, "vitamina_c": 0.9},
     "desperdicio": 0.0, "porcion_minima_g": 50.0, "porcion_maxima_g": 3500.0},
    {"id": 2, "nombre": "Queso fresco", "grupo": "Lacteos y huevos",
     "nutrientes": {"kcal": 264.0, "proteina": 24.0, "grasa": 20.0,
                    "carbohidrato": 2.0, "hierro": 0.5, "calcio": 700.0,
                    "vitamina_a": 200.0, "vitamina_c": 0.0},
     "desperdicio": 0.0, "porcion_minima_g": 50.0, "porcion_maxima_g": 3500.0},
    {"id": 3, "nombre": "Atun en aceite", "grupo": "Carnes y pescados",
     "nutrientes": {"kcal": 300.0, "proteina": 26.0, "grasa": 22.0,
                    "carbohidrato": 0.0, "hierro": 1.0, "calcio": 10.0,
                    "vitamina_a": 50.0, "vitamina_c": 0.0},
     "desperdicio": 0.0, "porcion_minima_g": 50.0, "porcion_maxima_g": 3500.0},
]


def construir_alimentos_falso(items):
    class TablaFalsa:
        def query(self, **kwargs):
            pk = kwargs["ExpressionAttributeValues"][":pk"]
            return {"Items": [i for i in items if i["pk"] == pk]}

    return construir_alimentos(None, None, CATALOGO, tabla=TablaFalsa())


class TablaHistoriaFalsa:
    def __init__(self, paginas):
        self.paginas = list(paginas)
        self.consultas = []

    def query(self, **kwargs):
        self.consultas.append(kwargs)
        return self.paginas.pop(0)


class DynamoHistoriaFalso:
    def __init__(self, tabla):
        self.tabla = tabla
        self.nombres = []

    def Table(self, nombre):
        self.nombres.append(nombre)
        return self.tabla


class PruebasApiPlanes(unittest.TestCase):
    def test_deriva_pisos_y_techos_con_dias(self):
        pisos, techos = derivar_pisos_y_techos(
            {"kcal": 2000.0}, CONFIG, 7)
        self.assertAlmostEqual(pisos["carbohidrato"], 910.0)
        self.assertAlmostEqual(pisos["grasa"], 311.11, places=1)
        self.assertAlmostEqual(techos["hierro"], 315.0)

    def test_requerimientos_y_metas_se_escalan_por_dias(self):
        semana = requerimientos_semanales({"kcal": 2000.0, "proteina": 56.0}, 7)
        self.assertEqual(semana, {"kcal": 14000.0, "proteina": 392.0})
        metas = metas_semanales(
            {"proteina": {"operador": ">=", "valor_dia": 154.0}}, 7)
        self.assertEqual(metas, {"proteina": (">=", 1078.0)})

    def test_escala_temporal_ajusta_topes_al_horizonte(self):
        self.assertAlmostEqual(escala_temporal(7), 1.0)
        self.assertAlmostEqual(escala_temporal(3), 3 / 7)
        self.assertAlmostEqual(escala_temporal(14), 2.0)

    def test_ids_excluidos_por_alergia_y_grupo(self):
        alimentos = [
            {"id": 1, "nombre": "Arroz grano blanco",
             "grupo": "Cereales y derivados"},
            {"id": 2, "nombre": "Queso fresco", "grupo": "Lacteos y huevos"},
            {"id": 3, "nombre": "Atun en aceite", "grupo": "Carnes y pescados"},
        ]
        ids = ids_excluidos(alimentos, ("queso",), ("carnes",))
        self.assertEqual(ids, (2,))

    def test_ids_excluidos_sin_coincidencias(self):
        alimentos = [{"id": 1, "nombre": "Arroz grano blanco",
                      "grupo": "Cereales y derivados"}]
        self.assertEqual(ids_excluidos(alimentos, ("man",), ("gluten",)), ())

    def test_ids_excluidos_por_grupo_de_alergia(self):
        alimentos = [
            {"id": 1, "nombre": "Queso fresco", "grupo": "Lacteos y huevos"},
            {"id": 2, "nombre": "Pan frances", "grupo": "Panaderia"},
            {"id": 3, "nombre": "Harina de trigo", "grupo": "Cereales y derivados"},
            {"id": 4, "nombre": "Arroz grano blanco", "grupo": "Cereales y derivados"},
            {"id": 5, "nombre": "Huevos", "grupo": "Lacteos y huevos"},
        ]
        self.assertEqual(ids_excluidos(alimentos, ("lacteos",), ()), (1,))
        self.assertEqual(ids_excluidos(alimentos, ("gluten",), ()), (2, 3))
        self.assertEqual(ids_excluidos(alimentos, ("huevo",), ()), (5,))
        self.assertEqual(ids_excluidos(alimentos, ("carnes",), ()), ())
        otros = [
            {"id": 1, "nombre": "Pollo entero", "grupo": "Carnes y pescados"},
            {"id": 2, "nombre": "Arroz grano blanco", "grupo": "Cereales y derivados"},
            {"id": 3, "nombre": "Zanahoria", "grupo": "Hortalizas"},
            {"id": 4, "nombre": "Manzana", "grupo": "Frutas"},
            {"id": 5, "nombre": "Lenteja", "grupo": "Legumbres"},
            {"id": 6, "nombre": "Yuca", "grupo": "Tuberculos y raices"},
        ]
        self.assertEqual(ids_excluidos(otros, ("carnes",), ()), (1,))
        carnes = [
            {"id": 1, "nombre": "Pollo entero", "grupo": "Carnes y pescados"},
            {"id": 2, "nombre": "Pescado bonito", "grupo": "Carnes y pescados"},
            {"id": 3, "nombre": "Res", "grupo": "Carnes y pescados"},
            {"id": 4, "nombre": "Cerdo", "grupo": "Carnes y pescados"},
            {"id": 5, "nombre": "Huevos", "grupo": "Lacteos y huevos"},
            {"id": 6, "nombre": "Leche fresca", "grupo": "Lacteos y huevos"},
        ]
        self.assertEqual(ids_excluidos(carnes, ("carne",), ()), (1, 3, 4))
        self.assertEqual(ids_excluidos(carnes, ("lacteos",), ()), (6,))
        self.assertEqual(ids_excluidos(otros, ("cereales",), ()), (2,))
        self.assertEqual(ids_excluidos(otros, ("verduras",), ()), (3,))
        self.assertEqual(ids_excluidos(otros, ("frutas",), ()), (4,))
        self.assertEqual(ids_excluidos(otros, ("legumbres",), ()), (5,))
        self.assertEqual(ids_excluidos(otros, ("tuberculos",), ()), (6,))

    def test_exclusiones_comparten_alias_de_alergias(self):
        alimentos = [
            {"id": 1, "nombre": "Huevos", "grupo": "Lacteos y huevos"},
            {"id": 2, "nombre": "Leche fresca", "grupo": "Lacteos y huevos"},
            {"id": 3, "nombre": "Pollo entero", "grupo": "Carnes y pescados"},
            {"id": 4, "nombre": "Pescado bonito", "grupo": "Carnes y pescados"},
            {"id": 5, "nombre": "Pan frances", "grupo": "Panaderia"},
            {"id": 6, "nombre": "Fideos tallarin", "grupo": "Cereales y derivados"},
        ]
        self.assertEqual(ids_excluidos(alimentos, (), ("lacteos",)), (2,))
        self.assertEqual(ids_excluidos(alimentos, (), ("carne",)), (3,))
        self.assertEqual(ids_excluidos(alimentos, (), ("gluten",)), (5, 6))

    def test_ids_excluidos_normaliza_tildes_y_mayusculas(self):
        alimentos = [
            {"id": 1, "nombre": "Platano", "grupo": "Frutas"},
            {"id": 2, "nombre": "Azucar comercial", "grupo": "Azucares"},
            {"id": 3, "nombre": "Higado de pollo", "grupo": "Carnes y pescados"},
        ]
        self.assertEqual(
            ids_excluidos(alimentos, ("Plátano",), ("AZÚCAR",)), (1, 2))
        self.assertEqual(ids_excluidos(alimentos, (), ("hígado",)), (3,))

    def test_techos_incluyen_tope_de_seguridad_de_proteina(self):
        config = {**CONFIG, "proteina_basal_g_por_kg": 0.8,
                  "proteina_meta_g_por_kg_max": 2.2}
        _, techos = derivar_pisos_y_techos(
            {"kcal": 2000.0, "proteina": 56.0}, config, 7, peso_kg=70.0)
        self.assertAlmostEqual(techos["proteina"], 70.0 * 2.2 * 7)

    def test_recetario_ambiente_extrae_lista_de_s3(self):
        recetas = json.loads(
            (api.resolver_ruta_datos("recetario.json")).read_text(
                encoding="utf-8"))

        class Cuerpo:
            def read(self):
                return json.dumps(recetas).encode()

        class S3:
            def get_object(self, **kwargs):
                return {"Body": Cuerpo()}

        with mock.patch("src.api_planes.boto3.client", return_value=S3()):
            lista = api.recetario_ambiente({"RECETARIO_BUCKET": "b"})
        self.assertIsInstance(lista, list)
        self.assertEqual(len(lista), len(recetas["recetas"]))

    def test_construir_alimentos_expone_edad_por_alimento_y_la_mas_vieja(self):
        items = [
            {"pk": "PRICE#Arroz grano blanco", "precio_min": "4.50",
             "fecha": "2026-12-21", "fuente": "metro"},
            {"pk": "PRICE#Queso fresco", "precio_min": "18.0",
             "fecha": "2026-12-27", "fuente": "wong"},
            {"pk": "PRICE#Atun en aceite", "precio_min": "0",
             "fecha": "2020-01-01"},
        ]
        alimentos, _, edad = construir_alimentos_falso(items)
        por_nombre = {a["nombre"]: a for a in alimentos}
        self.assertEqual(por_nombre["Arroz grano blanco"]["fuente"], "metro")
        self.assertEqual(por_nombre["Arroz grano blanco"]["precio_kg"], 4.5)
        self.assertEqual(por_nombre["Arroz grano blanco"]["fecha_precio"],
                         "2026-12-21")
        self.assertGreater(por_nombre["Arroz grano blanco"]["edad_precio"],
                           por_nombre["Queso fresco"]["edad_precio"])
        self.assertEqual(edad, por_nombre["Arroz grano blanco"]["edad_precio"])

    def test_construir_alimentos_excluye_precio_por_litro(self):
        class Tabla:
            def query(self, **kwargs):
                pk = kwargs["ExpressionAttributeValues"][":pk"]
                if pk == "PRICE#Arroz grano blanco":
                    return {"Items": [{"pk": pk, "precio_min": "4.50",
                                       "fecha": "2026-12-21",
                                       "unidad": "kg"}]}
                if pk == "PRICE#Queso fresco":
                    return {"Items": [{"pk": pk, "precio_min": "20.00",
                                       "fecha": "2026-12-21",
                                       "unidad": "L"}]}
                return {"Items": []}
        alimentos, excluidos, _ = construir_alimentos(
            None, None, CATALOGO, tabla=Tabla())
        self.assertEqual([a["nombre"] for a in alimentos],
                         ["Arroz grano blanco"])
        self.assertIn(("Queso fresco",
                       "precio por litro no convertible a gramos"), excluidos)

    def test_decimal_ignora_valores_invalidos(self):
        self.assertIsNone(api._decimal("abc"))
        self.assertIsNone(api._decimal("1,2"))
        self.assertIsNone(api._decimal("nan"))
        self.assertIsNone(api._decimal("inf"))
        self.assertEqual(api._decimal("4.20"), 4.2)

    def test_construir_alimentos_soporta_fecha_invalida(self):
        items = [{"pk": "PRICE#Arroz grano blanco", "precio_min": "x",
                  "fecha": "no-es-fecha"}]
        alimentos, excluidos, edad = construir_alimentos_falso(items)
        self.assertEqual(alimentos, [])
        self.assertEqual(excluidos[0][1], "precio ausente o invalido")
        self.assertIsNone(edad)

    def test_construir_alimentos_desde_precio_min(self):
        items = [{"pk": "PRICE#Arroz grano blanco", "precio_min": "4.50",
                  "fecha": "2026-12-21"}]
        alimentos, excluidos, _ = construir_alimentos_falso(items)
        self.assertEqual(len(alimentos), 1)
        self.assertEqual(alimentos[0]["precio_por_gramo"], 0.0045)
        self.assertEqual([e[0] for e in excluidos], ["Queso fresco",
                                                     "Atun en aceite"])

    def test_construir_alimentos_excluye_precio_invalido(self):
        items = [{"pk": "PRICE#Arroz grano blanco", "precio_min": "0",
                  "fecha": "2026-12-21"}]
        alimentos, excluidos, _ = construir_alimentos_falso(items)
        self.assertEqual(alimentos, [])
        self.assertEqual(excluidos[0][1], "precio ausente o invalido")

    def test_leer_historia_pagina_ordena_y_convierte_valores(self):
        tabla = TablaHistoriaFalsa([
            {"Items": [
                {"fecha": "2026-12-27", "precio_min": "4.20",
                 "precio_max": "4.90", "precio_mediana": "4.50",
                 "fuente": "plazavea"},
                {"fecha": "2026-12-21", "precio_min": 4.10,
                 "precio_max": None, "precio_mediana": "",
                 "fuente": "metro"},
            ], "LastEvaluatedKey": {"pk": "HIST#Arroz", "fecha": "2026-12-21"}},
            {"Items": [
                {"fecha": "2026-12-25", "precio_min": "4.30",
                 "precio_max": "5.00", "precio_mediana": "4.60",
                 "fuente": "plazavea"},
            ]},
        ])
        dynamo = DynamoHistoriaFalso(tabla)
        resultado = leer_historia(dynamo, "tabla", "Arroz",
                                  7, hoy=date(2026, 12, 27))
        self.assertEqual(dynamo.nombres, ["tabla"])
        self.assertEqual(resultado["alimento"], "Arroz")
        self.assertEqual(resultado["dias"], 7)
        self.assertEqual([p["fecha"] for p in resultado["puntos"]],
                         ["2026-12-21", "2026-12-25", "2026-12-27"])
        primero = resultado["puntos"][0]
        self.assertEqual(primero["precio_min"], 4.10)
        self.assertIsNone(primero["precio_max"])
        self.assertIsNone(primero["precio_mediana"])
        self.assertEqual(resultado["puntos"][2]["precio_mediana"], 4.50)
        self.assertEqual(len(tabla.consultas), 2)
        self.assertIn("KeyConditionExpression", tabla.consultas[0])
        self.assertIn("ExclusiveStartKey", tabla.consultas[1])

    def test_historia_valida_parametros(self):
        casos = [
            ({}, "alimento requerido"),
            ({"alimento": "  "}, "alimento requerido"),
            ({"alimento": "Arroz grano blanco", "dias": "abc"},
             "dias no numerico"),
            ({"alimento": "Arroz grano blanco", "dias": "0"},
             "dias fuera del rango"),
            ({"alimento": "Arroz grano blanco", "dias": "366"},
             "dias fuera del rango"),
        ]
        for parametros, mensaje in casos:
            with self.subTest(parametros=parametros):
                respuesta = historia(
                    {"queryStringParameters": parametros}, None)
                self.assertEqual(respuesta["statusCode"], 400)
                self.assertIn(mensaje, json.loads(respuesta["body"])["error"])

    def test_historia_usa_dias_por_defecto_y_consulta_la_serie(self):
        with patch("src.api_planes.cargar_configuracion",
                   return_value={"DYNAMODB_TABLE": "tabla"}), \
             patch("src.api_planes.boto3.resource") as recurso, \
             patch("src.api_planes.leer_historia",
                   return_value={"alimento": "Arroz grano blanco", "dias": 7,
                                 "puntos": []}) as leer:
            respuesta = historia(
                {"queryStringParameters": {
                    "alimento": "Arroz grano blanco"}}, None)
        self.assertEqual(respuesta["statusCode"], 200)
        leer.assert_called_once_with(
            recurso.return_value, "tabla", "Arroz grano blanco", 7)

    def test_plan_solo_revision_valida_sin_consumir_cupo_ni_resolver(self):
        cuerpo = {
            "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                        "estatura_cm": 170.0, "actividad": "moderado"},
            "objetivo": {"tipo": "max_proteina"},
            "presupuesto_semanal": 200.0,
            "solo_revision": True,
        }
        with patch("src.api_planes.cargar_configuracion",
                   return_value={"DYNAMODB_TABLE": "tabla"}), \
             patch("src.api_planes.boto3.resource") as recurso, \
             patch("src.api_planes.resolver_alternativas") as solver:
            respuesta = plan(
                {"routeKey": "POST /planes", "body": json.dumps(cuerpo)},
                None)
        self.assertEqual(respuesta["statusCode"], 200)
        datos = json.loads(respuesta["body"])
        self.assertEqual(datos["estado"], "valido")
        self.assertEqual(datos["objetivo"], "max_proteina")
        self.assertEqual(datos["objetivos"], ["max_proteina"])
        self.assertAlmostEqual(datos["metas"]["proteina"]["valor_dia"], 140.0)
        self.assertNotIn("presupuesto", datos)
        self.assertIn("kcal", datos["requerimientos"])
        solver.assert_not_called()
        recurso.return_value.Table.assert_called_once_with("tabla")
        tabla = recurso.return_value.Table.return_value
        tabla.get_item.assert_not_called()
        tabla.put_item.assert_not_called()

    def test_plan_rechaza_cuerpo_json_invalido_o_no_objeto(self):
        for cuerpo in ("{", "[]", '"texto"', None):
            with self.subTest(cuerpo=cuerpo):
                evento = {"routeKey": "POST /planes", "body": cuerpo}
                respuesta = plan(evento, None)
                self.assertEqual(respuesta["statusCode"], 400)
                self.assertEqual(
                    json.loads(respuesta["body"])["estado"], "invalido")

    def test_historia_rechaza_alimento_invalido_o_largo(self):
        for alimento in ("producto inexistente", "x" * 300, "A", "arr",
                         "Arroz"):
            with self.subTest(alimento=alimento[:20]):
                respuesta = api.historia(
                    {"queryStringParameters": {"alimento": alimento}}, None)
                self.assertEqual(respuesta["statusCode"], 400)
                self.assertIn("invalido", json.loads(respuesta["body"])["error"])

    def test_canasta_sin_ranuras_reporta_infacible(self):
        canasta = api.canasta_sin_ranuras(
            ["tuberculos"], {"objetivo": "min_costo", "metas": {}},
            5.0, 0)
        self.assertEqual(canasta["estado"], "infactible")
        self.assertIn("tuberculos", canasta["mensaje"])
        self.assertEqual(canasta["conflicto"]["ranuras"], ["tuberculos"])

    def test_plan_solo_revision_rechaza_datos_invalidos(self):
        cuerpo = {
            "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                        "estatura_cm": 170.0, "actividad": "moderado"},
            "objetivo": {"tipo": "max_proteina"},
            "presupuesto_semanal": 200.0,
            "dias": 30,
            "solo_revision": True,
        }
        with patch("src.api_planes.cargar_configuracion",
                   return_value={"DYNAMODB_TABLE": "tabla"}), \
             patch("src.api_planes.boto3.resource"):
            respuesta = plan(
                {"routeKey": "POST /planes", "body": json.dumps(cuerpo)},
                None)
        self.assertEqual(respuesta["statusCode"], 400)
        self.assertEqual(json.loads(respuesta["body"])["estado"], "invalido")


TRIGGER_PLAN = {
    "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                "estatura_cm": 170.0, "actividad": "moderado"},
    "objetivo": {"tipo": "min_costo"},
    "presupuesto_semanal": 200.0,
}

CONFIG_PLAN = {
    "DYNAMODB_TABLE": "t",
    "carbohidrato_piso_g_dia": 130.0,
    "grasa_pct_energia_min": 0.2,
    "limites_superiores": {"hierro": 45.0, "calcio": 2500.0,
                           "vitamina_a": 3000.0, "vitamina_c": 2000.0},
}

ALIMENTO_PLAN = {
    "id": 1, "nombre": "Arroz grano blanco", "grupo": "Cereales",
    "precio_por_gramo": 0.0045, "desperdicio": 0.0,
    "m_gramos": 50.0, "M_gramos": 3500.0,
    "nutrientes": {"kcal": 358.0, "proteina": 7.8, "grasa": 0.7,
                   "carbohidrato": 77.6, "hierro": 3.6, "calcio": 6.0,
                   "vitamina_a": 0.0, "vitamina_c": 0.9},
}


class TablaFalsaPlan:
    def __init__(self):
        self.items = []

    def get_item(self, Key):
        return {}

    def put_item(self, Item):
        self.items.append(Item)


class DynamoFalsoPlan:
    def __init__(self):
        self.tabla = TablaFalsaPlan()

    def Table(self, nombre):
        return self.tabla


class PruebasPlanCompleto(unittest.TestCase):
    def test_plan_genera_canasta_y_guarda_cache(self):
        dynamo = DynamoFalsoPlan()
        alternativa = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [ALIMENTO_PLAN], "nutrientes": {"kcal": 14000.0},
            "margen_abarrote": 2.0,
        }
        evento = {"body": json.dumps({**TRIGGER_PLAN,
                                      "nota_redaccion": "sin picante"})}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=CONFIG_PLAN), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([ALIMENTO_PLAN], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[alternativa]) as resolver, \
             mock.patch("src.api_planes.recetario_ambiente",
                        return_value=[]), \
             mock.patch("src.api_planes.filtrar_por_ingredientes",
                        return_value=[]), \
             mock.patch("src.api_planes.redactar_menu",
                        return_value={"dias": []}):
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)
        cuerpo = json.loads(respuesta["body"])
        self.assertEqual(cuerpo["estado"], "optimo")
        self.assertEqual(cuerpo["base_peso"], "crudo")
        self.assertEqual(len(dynamo.tabla.items), 1)
        self.assertIn("expires_at", dynamo.tabla.items[0])
        llamada = resolver.call_args
        self.assertIsNone(llamada.kwargs["presupuesto"])
        self.assertIn("bandas_seguras", llamada.kwargs)
        for micro in ("hierro", "calcio", "vitamina_a", "vitamina_c"):
            self.assertEqual(
                llamada.kwargs["bandas_seguras"][micro][1],
                llamada.kwargs["techos"][micro])

    def test_respaldo_determinista_no_depende_de_preferencia(self):
        dynamo = DynamoFalsoPlan()
        alternativa = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [ALIMENTO_PLAN], "nutrientes": {"kcal": 14000.0},
            "margen_abarrote": 2.0, "dias": 7,
        }
        evento = {"body": json.dumps({
            **TRIGGER_PLAN, "nota_redaccion": "muy rapido y simple"})}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=CONFIG_PLAN), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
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
             mock.patch("src.api_planes.redactar_menu", return_value=None), \
             mock.patch("src.api_planes.menu_determinista",
                        return_value={"dias": []}) as determinista:
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)
        determinista.assert_called_once()
        self.assertNotIn("nota_redaccion", determinista.call_args.kwargs)

    def test_redactar_menu_acepta_plan_libre_completo(self):
        canasta = {
            "dias": 7,
            "alimentos": [{
                "nombre": "Arroz grano blanco", "gramos": 700.0,
                "precio_por_gramo": 0.01,
                "nutrientes": {"kcal": 358.0}, "desperdicio": 0.0,
            }],
            "costo_alimentos": 7.0,
            "nutrientes": {"kcal": 2506.0},
        }
        dia = {"comidas": [{
            "nombre": "Arroz",
            "ingredientes": {"Arroz grano blanco": 100.0},
            "pasos": ["Pesar en crudo el arroz y cocinarlo."]}]}
        texto = json.dumps({"dias": [dia for _ in range(7)]})
        with mock.patch("src.api_planes.llamar_bedrock", return_value=texto):
            menu = api.redactar_menu(
                {"BEDROCK_MODEL_ID": "x"}, canasta, [], "")
        self.assertIsNotNone(menu)
        self.assertEqual(len(menu["dias"]), 7)
        self.assertTrue(api.validar_menu(menu, canasta, [])["valido"])

    def test_redactar_menu_rechaza_plan_incompleto(self):
        canasta = {
            "dias": 7,
            "alimentos": [{
                "nombre": "Arroz grano blanco", "gramos": 700.0,
                "precio_por_gramo": 0.01,
                "nutrientes": {"kcal": 358.0}, "desperdicio": 0.0,
            }],
            "costo_alimentos": 7.0,
            "nutrientes": {"kcal": 2506.0},
        }
        dia = {"comidas": [{
            "nombre": "Arroz",
            "ingredientes": {"Arroz grano blanco": 100.0},
            "pasos": ["Pesar en crudo el arroz y cocinarlo."]}]}
        texto = json.dumps({"dias": [dia]})
        with mock.patch("src.api_planes.llamar_bedrock", return_value=texto):
            menu = api.redactar_menu(
                {"BEDROCK_MODEL_ID": "x"}, canasta, [], "")
        self.assertIsNone(menu)

    def test_mensajes_menu_no_incluye_todas_las_alternativas(self):
        canasta = {
            "dias": 7,
            "alimentos": [{"nombre": "Arroz grano blanco", "gramos": 500,
                           "nutrientes": {"kcal": 358}}],
            "todas": [{"alimentos": [{"nombre": "X" * 1000}]}] * 5,
            "alternativas": [{"alimentos": [{"nombre": "Y" * 1000}]}] * 5,
        }
        mensajes = api._mensajes_menu(canasta, [], "sin picante")
        contenido = mensajes[-1]["content"]
        self.assertNotIn("todas", contenido)
        self.assertNotIn("alternativas", contenido)
        self.assertIn("Arroz grano blanco", contenido)
        self.assertIn('"prioridad_preferencia": "alta"', contenido)
        self.assertIn('"alimentos_canasta"', contenido)
        self.assertIn('"dias_plan"', contenido)
        self.assertNotIn("reparto_comidas", contenido)
        self.assertIn("sin picante", contenido)
        self.assertLess(
            api.estimar_tokens(mensajes, 2000) * 2, 16000)

    def test_clave_plan_agrupa_personas_y_metas_vecinas(self):
        from src.validador_trigger import validar
        from src.requerimientos import cargar_configuracion
        base = {"edad": 30, "sexo": "varon", "estatura_cm": 170.0,
                "actividad": "moderado"}
        from src.cache_planes import bucket_requerimiento
        claves = []
        for peso in (70.0, 70.1):
            persona = {**base, "peso_kg": peso}
            revision = validar({"persona": persona,
                                "objetivo": {"tipo": "min_costo"}})
            req = requerimientos_semanales(revision["requerimientos"], 7)
            req_dia = {n: bucket_requerimiento(v / 7)
                       for n, v in req.items()}
            pisos, techos = derivar_pisos_y_techos(
                req_dia, cargar_configuracion(), 7)
            claves.append(clave_plan(
                req, "min_costo", {}, (), "2026-12-28", 7,
                pisos_minimos=pisos, techos=techos))
        self.assertEqual(claves[0], claves[1])
        desde = validar({"persona": {**base, "peso_kg": 70.0},
                         "objetivo": {"tipo": "min_costo"},
                         "metas": [{"nutriente": "proteina",
                                    "operador": ">=",
                                    "valor": 1057.0 / 7}]})
        hasta = validar({"persona": {**base, "peso_kg": 70.0},
                         "objetivo": {"tipo": "min_costo"},
                         "metas": [{"nutriente": "proteina",
                                    "operador": ">=",
                                    "valor": 1057.5 / 7}]})
        claves_meta = []
        for revision in (desde, hasta):
            req = requerimientos_semanales(revision["requerimientos"], 7)
            metas = metas_semanales(revision["metas"], 7)
            claves_meta.append(clave_plan(
                req, "min_costo", metas, (), "2026-12-28", 7,
                pisos_minimos=derivar_pisos_y_techos(
                    revision["requerimientos"], cargar_configuracion(), 7,
                    peso_kg=70.0)[0],
                techos=derivar_pisos_y_techos(
                    revision["requerimientos"], cargar_configuracion(), 7,
                    peso_kg=70.0)[1]))
        self.assertEqual(claves_meta[0], claves_meta[1])

    def test_leer_nutri_reintenta_unprocessed_keys(self):
        from src.api_planes import _leer_nutri_lote
        base = api.cargar_catalogo_alimentos()
        nombre = base[0]["nombre"]

        class Cliente:
            def __init__(self):
                self.llamadas = 0

            def batch_get_item(self, RequestItems):
                self.llamadas += 1
                tabla = next(iter(RequestItems))
                if self.llamadas == 1:
                    return {
                        "Responses": {tabla: []},
                        "UnprocessedKeys": {tabla: {"Keys": [{
                            "pk": f"NUTRI#{nombre}", "fecha": "actual"}]}},
                    }
                return {"Responses": {tabla: [{
                    "pk": f"NUTRI#{nombre}", "fecha": "actual",
                    "composicion": {"kcal": 1.0}}]}}

        class Tabla:
            def __init__(self):
                self.cliente = Cliente()
                self.name = "tabla"
                self.meta = type("Meta", (), {"client": self.cliente})()

        tabla = Tabla()
        items = _leer_nutri_lote(tabla, base[:1])
        self.assertEqual(tabla.cliente.llamadas, 2)
        self.assertEqual(items[f"NUTRI#{nombre}"]["composicion"]["kcal"], 1.0)

    def test_bucket_meta_respeta_direccion(self):
        from src.cache_planes import bucket_meta
        self.assertGreaterEqual(bucket_meta(1057.0, ">=", FACTOR_BUCKET), 1057.0)
        self.assertLessEqual(bucket_meta(14350.0, "<=", FACTOR_BUCKET), 14350.0)
        self.assertGreaterEqual(bucket_meta(151.0 * 7, ">=", FACTOR_BUCKET),
                                151.0 * 7)
        self.assertLessEqual(bucket_meta(2050.0 * 7, "<=", FACTOR_BUCKET),
                             2050.0 * 7)

    def test_banda_segura_cubre_todo_el_bucket(self):
        for valor in (100.0, 1000.0, 1965.0, 5000.0):
            bucket_valor = bucket(valor, FACTOR_BUCKET)
            paso = max(1.0, 10 ** math.floor(math.log10(bucket_valor))
                       * FACTOR_BUCKET)
            minimo_bucket = bucket_valor - paso / 2.0
            maximo_bucket = bucket_valor + paso / 2.0
            piso, techo = banda_segura(bucket_valor, FACTOR_BUCKET)
            self.assertGreaterEqual(piso, 0.9 * maximo_bucket - 1e-9)
            self.assertLessEqual(techo, 1.1 * minimo_bucket + 1e-9)

    def test_plan_alternativa_en_cache_miss_genera_menu_y_cache(self):
        dynamo = DynamoFalsoPlan()
        optimo = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [ALIMENTO_PLAN], "nutrientes": {"kcal": 14000.0},
            "margen_abarrote": 2.0,
        }
        alternativa = {
            **optimo, "estado": "alternativa_1", "costo_total": 13.0,
        }
        evento = {"body": json.dumps({
            **TRIGGER_PLAN, "narrar_alternativa": 1})}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=CONFIG_PLAN), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([ALIMENTO_PLAN], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[optimo, alternativa]), \
             mock.patch("src.api_planes.recetario_ambiente", return_value=[]), \
             mock.patch("src.api_planes.filtrar_por_ingredientes",
                        return_value=[]), \
             mock.patch("src.api_planes.redactar_menu",
                        return_value={"dias": []}):
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)
        cuerpo = json.loads(respuesta["body"])
        self.assertEqual(cuerpo["estado"], "alternativa_1")
        self.assertIn("menu", cuerpo)
        self.assertIn("rango_costo", cuerpo)
        self.assertEqual(len(dynamo.tabla.items), 1)

    def test_plan_con_bedrock_caido_devuelve_canasta_sin_narrativa(self):
        dynamo = DynamoFalsoPlan()
        gramos = 4000.0
        costo_alimentos = round(gramos * ALIMENTO_PLAN["precio_por_gramo"], 2)
        kcal = round(358.0 * gramos / 100.0, 2)
        alternativa = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": costo_alimentos,
            "costo_total": round(costo_alimentos + 2.0, 2),
            "alimentos": [dict(ALIMENTO_PLAN, gramos=gramos)],
            "nutrientes": {"kcal": kcal},
            "margen_abarrote": 2.0,
        }

        class ClienteFalla:
            def invoke_model(self, **kwargs):
                raise RuntimeError("bedrock caido")

        evento = {"body": json.dumps(TRIGGER_PLAN)}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value={**CONFIG_PLAN,
                                      "BEDROCK_MODEL_ID": "deepseek.v3.2"}), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.boto3.client",
                        return_value=ClienteFalla()), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([ALIMENTO_PLAN], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[alternativa]), \
             mock.patch("src.api_planes.recetario_ambiente", return_value=[]), \
             mock.patch("src.api_planes.filtrar_por_ingredientes",
                        return_value=[]):
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)
        cuerpo = json.loads(respuesta["body"])
        self.assertEqual(len(cuerpo["menu"]["dias"]), 7)
        self.assertTrue(cuerpo["menu"]["dias"][0]["comidas"])
        self.assertTrue(api.validar_menu(
            cuerpo["menu"], cuerpo, [])["valido"])

    def test_cargar_catalogo_alimentos_lee_nutri_por_lote_y_completo(self):
        base = api.cargar_catalogo_alimentos()
        completo = dict(base[0]["nutrientes"])
        completo["kcal"] = 123.0

        class Cliente:
            def __init__(self):
                self.llamadas = []

            def batch_get_item(self, RequestItems):
                self.llamadas.append(RequestItems)
                nombre = next(iter(RequestItems))
                return {"Responses": {nombre: [{
                    "pk": f"NUTRI#{base[0]['nombre']}",
                    "fecha": "actual",
                    "composicion": completo,
                    "grupo": "Prueba",
                }]}}

        class Tabla:
            def __init__(self):
                self.cliente = Cliente()
                self.name = "tabla"
                self.meta = type("Meta", (), {"client": self.cliente})()

            def get_item(self, Key):
                raise AssertionError("no debe leer item por item")

        tabla = Tabla()
        alimentos = api.cargar_catalogo_alimentos(tabla)
        self.assertEqual(len(tabla.cliente.llamadas), 1)
        self.assertEqual(alimentos[0]["nutrientes"], completo)
        self.assertEqual(alimentos[0]["grupo"], "Prueba")
        parcial = dict(completo)
        parcial.pop("hierro")
        tabla.cliente.batch_get_item = lambda RequestItems: {
            "Responses": {"tabla": [{
                "pk": f"NUTRI#{base[0]['nombre']}",
                "fecha": "actual",
                "composicion": parcial,
            }]}}
        alimentos = api.cargar_catalogo_alimentos(tabla)
        self.assertEqual(alimentos[0]["nutrientes"], base[0]["nutrientes"])

    def test_plan_combina_seguridad_con_configuracion_de_entorno(self):
        dynamo = DynamoFalsoPlan()
        alternativa = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [ALIMENTO_PLAN], "nutrientes": {"kcal": 14000.0},
            "margen_abarrote": 2.0,
        }
        evento = {"body": json.dumps(TRIGGER_PLAN)}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value={"DYNAMODB_TABLE": "t"}), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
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
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)

    def test_max_proteina_limita_fuentes_a_pollo_pavo_y_huevos(self):
        alimentos = [
            {"nombre": "Pechuga de pollo", "grupo": "Carnes y pescados"},
            {"nombre": "Pollo entero", "grupo": "Carnes y pescados"},
            {"nombre": "Pavo", "grupo": "Carnes y pescados"},
            {"nombre": "Pechuga de pavo", "grupo": "Carnes y pescados"},
            {"nombre": "Huevos", "grupo": "Lacteos y huevos"},
            {"nombre": "Queso fresco", "grupo": "Lacteos y huevos"},
            {"nombre": "Lenteja", "grupo": "Legumbres"},
            {"nombre": "Arroz grano blanco", "grupo": "Cereales y derivados"},
        ]
        ranuras = [
            {"ranura": "proteina_animal", "candidatos": [
                "Pollo entero", "Pechuga de pollo", "Pavo",
                "Pechuga de pavo"]},
            {"ranura": "lacteos_huevos", "candidatos": [
                "Queso fresco", "Huevos"]},
            {"ranura": "legumbres", "candidatos": ["Lenteja"]},
            {"ranura": "cereales", "candidatos": ["Arroz grano blanco"]},
        ]
        filtrados, ranuras_filtradas = api.filtrar_para_max_proteina(
            alimentos, ranuras)
        self.assertEqual(
            {a["nombre"] for a in filtrados},
            {"Pechuga de pollo", "Pechuga de pavo", "Huevos",
             "Arroz grano blanco"})
        self.assertEqual(
            [r["ranura"] for r in ranuras_filtradas],
            ["proteina_animal", "lacteos_huevos", "cereales"])
        por_ranura = {r["ranura"]: r for r in ranuras_filtradas}
        self.assertEqual(
            por_ranura["proteina_animal"]["candidatos"],
            ["Pechuga de pollo", "Pechuga de pavo"])
        self.assertEqual(por_ranura["lacteos_huevos"]["candidatos"],
                         ["Huevos"])

    def test_plan_ignora_presupuesto_enviado_por_el_cliente(self):
        dynamo = DynamoFalsoPlan()
        alternativa = {
            "estado": "optimo_sin_presupuesto", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [ALIMENTO_PLAN], "nutrientes": {"kcal": 14000.0},
            "margen_abarrote": 2.0,
        }
        evento = {"body": json.dumps({**TRIGGER_PLAN,
                                      "presupuesto_semanal": 0})}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=CONFIG_PLAN), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([ALIMENTO_PLAN], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[alternativa]) as resolver, \
             mock.patch("src.api_planes.recetario_ambiente", return_value=[]), \
             mock.patch("src.api_planes.filtrar_por_ingredientes",
                        return_value=[]), \
             mock.patch("src.api_planes.redactar_menu",
                        return_value={"dias": []}):
            api.plan(evento, None)
        self.assertIsNone(resolver.call_args.kwargs["presupuesto"])

    def test_clave_de_cache_usa_version_precios_del_servidor(self):
        class TablaVersion(TablaFalsaPlan):
            def get_item(self, Key):
                if Key["pk"] == "META#version":
                    return {"Item": {"version": "2026-12-01T10:00:00+00:00"}}
                return {}

        dynamo = DynamoFalsoPlan()
        dynamo.tabla = TablaVersion()
        alternativa = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [ALIMENTO_PLAN], "nutrientes": {"kcal": 14000.0},
            "margen_abarrote": 2.0,
        }
        evento = {"body": json.dumps({**TRIGGER_PLAN,
                                      "version_precios": "1999-01-01"})}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=CONFIG_PLAN), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([ALIMENTO_PLAN], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[alternativa]), \
             mock.patch("src.api_planes.clave_plan") as clave, \
             mock.patch("src.api_planes.recetario_ambiente", return_value=[]), \
             mock.patch("src.api_planes.filtrar_por_ingredientes",
                        return_value=[]), \
             mock.patch("src.api_planes.redactar_menu",
                        return_value={"dias": []}):
            clave.return_value = "clave"
            api.plan(evento, None)
        self.assertEqual(clave.call_args.args[4], "2026-12-01")

    def test_log_de_intervencion_bedrock_en_narrativa(self):
        import io
        from contextlib import redirect_stdout

        class Cuerpo:
            def read(self):
                return json.dumps(
                    {"amazon-bedrock-guardrailAction": "INTERVENED"}).encode()

        class Cliente:
            def invoke_model(self, **kwargs):
                return {"body": Cuerpo()}

        salida = io.StringIO()
        with patch("src.api_planes.boto3.client", return_value=Cliente()), \
             redirect_stdout(salida):
            self.assertIsNone(api.llamar_bedrock(
                {"BEDROCK_MODEL_ID": "deepseek.v3.2",
                 "GUARDRAIL_ID": "gr", "GUARDRAIL_VERSION": "1"}, []))
        self.assertIn("guardrail_rechazo", salida.getvalue())

    def test_clave_de_cache_no_depende_del_peso_exacto(self):
        config = {**CONFIG, "proteina_basal_g_por_kg": 0.8,
                  "proteina_meta_g_por_kg_max": 2.2,
                  "grasa_pct_energia_max": 0.35}
        req_a = {n: bucket(v, FACTOR_BUCKET)
                 for n, v in requerimientos_semanales(
                     {"kcal": 2000.0, "proteina": 56.0, "grasa": 70.0,
                      "carbohidrato": 343.0}, 7).items()}
        req_b = {n: bucket(v, FACTOR_BUCKET)
                 for n, v in requerimientos_semanales(
                     {"kcal": 2000.0, "proteina": 56.32, "grasa": 70.0,
                      "carbohidrato": 343.0}, 7).items()}
        self.assertEqual(req_a, req_b)
        pisos_a, techos_a = derivar_pisos_y_techos(req_a, config, 7)
        pisos_b, techos_b = derivar_pisos_y_techos(req_b, config, 7)
        argumentos = dict(objetivo="min_costo", metas={},
                          alergias=(), version_precios="2026-12-27", dias=7)
        self.assertEqual(
            clave_plan(req_a, pisos_minimos=pisos_a, techos=techos_a,
                       **argumentos),
            clave_plan(req_b, pisos_minimos=pisos_b, techos=techos_b,
                       **argumentos))

    def test_plan_usa_requerimientos_bucketeados_para_techos(self):
        dynamo = DynamoFalsoPlan()
        alternativa = {
            "estado": "optimo", "objetivo": "min_costo",
            "costo_alimentos": 10.0, "costo_total": 12.0,
            "alimentos": [ALIMENTO_PLAN], "nutrientes": {"kcal": 14000.0},
            "margen_abarrote": 2.0,
        }
        evento = {"body": json.dumps(TRIGGER_PLAN)}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value=CONFIG_PLAN), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=dynamo), \
             mock.patch("src.api_planes.contador_quota", return_value=True), \
             mock.patch("src.api_planes.construir_alimentos",
                        return_value=([ALIMENTO_PLAN], [], 0)), \
             mock.patch("src.api_planes.cargar_ranuras", return_value={}), \
             mock.patch("src.api_planes.ranuras_del_catalogo",
                        return_value=({}, [])), \
             mock.patch("src.api_planes.resolver_alternativas",
                        return_value=[alternativa]) as resolver, \
             mock.patch("src.api_planes.recetario_ambiente", return_value=[]), \
             mock.patch("src.api_planes.filtrar_por_ingredientes",
                        return_value=[]), \
             mock.patch("src.api_planes.redactar_menu",
                        return_value={"dias": []}):
            api.plan(evento, None)
        techos = resolver.call_args.kwargs["techos"]
        self.assertIn("proteina", techos)
        self.assertLessEqual(techos["proteina"], 70.0 * 2.2 * 7)
        self.assertAlmostEqual(techos["proteina"],
                               (56.0 - 0.5) / 0.8 * 2.2 * 7)

    def test_techo_proteina_no_supera_peso_real(self):
        config = {**CONFIG, "proteina_basal_g_por_kg": 0.8,
                  "proteina_meta_g_por_kg_max": 2.2}
        _, techos = derivar_pisos_y_techos(
            {"kcal": 2500.0, "proteina": 61.0}, config, 7,
            holgura_proteina_g_dia=0.5)
        self.assertAlmostEqual(techos["proteina"],
                               (61.0 - 0.5) / 0.8 * 2.2 * 7)
        self.assertLessEqual(techos["proteina"], 76.0 * 2.2 * 7)

    def test_item_cache_usa_fecha_actual_fija(self):
        from src.cache_planes import item_cache
        item = item_cache("x", {"estado": "optimo"})
        self.assertEqual(item["fecha"], "actual")
        self.assertIn("expires_at", item)

    def test_clave_de_cache_agrupa_mismo_bucket_y_tildes(self):
        base = {"kcal": 17549.7, "proteina": 392.0}
        vecino = {"kcal": 17549.7 - 1.0, "proteina": 392.0}
        self.assertEqual(bucket(base["kcal"], FACTOR_BUCKET),
                         bucket(vecino["kcal"], FACTOR_BUCKET))
        argumentos = dict(
            objetivo="min_costo",
            metas={"proteina": (">=", 1078.0)},
            alergias=("mani",), version_precios="2026-12-27", dias=7,
        )
        self.assertEqual(clave_plan(base, **argumentos),
                         clave_plan(vecino, **argumentos))
        self.assertEqual(
            clave_plan(base, **{**argumentos, "alergias": ("Maní",)}),
            clave_plan(base, **argumentos))


    def test_techos_incluyen_tope_de_grasa_del_35_por_ciento(self):
        _, techos = derivar_pisos_y_techos(
            {"kcal": 2000.0},
            {**CONFIG, "grasa_pct_energia_max": 0.35}, 7)
        self.assertAlmostEqual(techos["grasa"],
                               0.35 * 2000.0 * 7 / 9.0, places=2)

    def test_clave_de_cache_agrupa_alergias_y_varia_con_parametros(self):
        base = {"kcal": 17549.7, "proteina": 392.0}
        argumentos = dict(
            objetivo="min_costo", metas={},
            version_precios="2026-12-27", dias=7,
        )
        self.assertEqual(
            clave_plan(base, alergias=("cacahuate",), **argumentos),
            clave_plan(base, alergias=("mani",), **argumentos))
        self.assertEqual(
            clave_plan(base, alergias=("huevos",), **argumentos),
            clave_plan(base, alergias=("huevo",), **argumentos))
        self.assertNotEqual(
            clave_plan(base, alergias=("mani",), **argumentos),
            clave_plan(base, alergias=("lacteos",), **argumentos))
        self.assertNotEqual(
            clave_plan(base, alergias=(), ranuras=[], **argumentos),
            clave_plan(base, alergias=(), ranuras=[{"ranura": "x"}],
                       **argumentos))
        self.assertNotEqual(
            clave_plan(base, alergias=(), margen_abarrote=0.0, **argumentos),
            clave_plan(base, alergias=(), margen_abarrote=10.0, **argumentos))
        self.assertNotEqual(
            clave_plan(base, alergias=("gluten",), **argumentos),
            clave_plan(base, alergias=(), exclusiones=("gluten",),
                       **argumentos))
        self.assertNotEqual(
            clave_plan(base, alergias=(),
                       bandas={"hierro": (0.9, 45.0)}, **argumentos),
            clave_plan(base, alergias=(),
                       bandas={"hierro": (0.9, 27.0)}, **argumentos))


class PruebasBedrockGuardrail(unittest.TestCase):
    def test_llamar_bedrock_pasa_guardrail_y_respeta_intervencion(self):
        class Cuerpo:
            def __init__(self, datos):
                self.datos = datos

            def read(self):
                return json.dumps(self.datos).encode()

        class Cliente:
            def __init__(self):
                self.parametros = []

            def invoke_model(self, **kwargs):
                self.parametros.append(kwargs)
                return {"body": Cuerpo(
                    {"amazon-bedrock-guardrailAction": "INTERVENED"})}

        cliente = Cliente()
        with patch("src.api_planes.boto3.client", return_value=cliente):
            salida = llamar_bedrock(
                {"BEDROCK_MODEL_ID": "deepseek.v3.2",
                 "GUARDRAIL_ID": "gr-1", "GUARDRAIL_VERSION": "1"},
                [{"role": "user", "content": "hola"}])
        self.assertIsNone(salida)
        self.assertEqual(cliente.parametros[0]["guardrailIdentifier"], "gr-1")
        self.assertEqual(cliente.parametros[0]["guardrailVersion"], "1")


class PruebasCacheDosPersonas(unittest.TestCase):
    def test_dos_personas_en_el_mismo_bucket_reciben_canasta_valida(self):
        from src.solver import resolver
        from tests.test_solver import (
            ALIMENTOS,
            GRUPOS_PROTEINA,
            GRUPOS_VERDURA,
            REQUERIMIENTOS_ADULTO,
        )

        persona_a = {n: v for n, v in REQUERIMIENTOS_ADULTO.items()}
        persona_b = {n: round(v * 1.0001, 2)
                     for n, v in REQUERIMIENTOS_ADULTO.items()}
        bucket_a = {n: bucket(v, FACTOR_BUCKET) for n, v in persona_a.items()}
        bucket_b = {n: bucket(v, FACTOR_BUCKET) for n, v in persona_b.items()}
        self.assertEqual(bucket_a, bucket_b)
        argumentos = dict(objetivo="min_costo", metas={},
                          alergias=(), version_precios="2026-12-27", dias=7)
        self.assertEqual(clave_plan(persona_a, **argumentos),
                         clave_plan(persona_b, **argumentos))
        self.assertNotEqual(
            clave_plan(persona_a, objetivo="max_proteina", metas={},
                       alergias=(), version_precios="2026-12-27", dias=7),
            clave_plan(persona_a, **argumentos))
        canasta = resolver(
            ALIMENTOS, bucket_a, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            objetivo="min_costo")
        self.assertEqual(canasta["estado"], "optimo")
        bandas = {n: banda_segura(v, FACTOR_BUCKET)
                  for n, v in bucket_a.items()}
        canasta_segura = resolver(
            ALIMENTOS, bucket_a, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            objetivo="min_costo", bandas_seguras=bandas)
        self.assertEqual(canasta_segura["estado"], "optimo")
        for nutriente, valor in canasta_segura["nutrientes"].items():
            self.assertGreaterEqual(
                valor, 0.9 * persona_a[nutriente] - 2.0, nutriente)
            self.assertLessEqual(
                valor, 1.1 * persona_b[nutriente] + 2.0, nutriente)


class PruebasCuotaRenarracion(unittest.TestCase):
    def test_cache_sin_menu_no_renarra_sin_reintentar(self):
        plan_cacheado = {
            "todas": [{"estado": "optimo", "objetivo": "min_costo",
                       "alimentos": [], "nutrientes": {},
                       "costo_alimentos": 1.0, "costo_total": 1.0}],
            "narrada": 0,
            "nota_hash": api.hashlib.sha256(b"").hexdigest()[:12],
            "version_narrativa": api.PROMPTS_VERSION,
            "version_plan": api.VERSION_PLAN,
            "alternativas": [],
            "menu": {"nota": "sin narrativa"},
        }
        cacheada = {"canasta": json.dumps(plan_cacheado),
                    "expires_at": 9999999999}

        class Tabla:
            def get_item(self, Key):
                if Key["pk"].startswith("CACHE#"):
                    return {"Item": cacheada}
                return {}

        class Dynamo:
            def Table(self, nombre):
                return Tabla()

        evento = {"body": json.dumps(TRIGGER_PLAN)}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value={**CONFIG_PLAN,
                                      "BEDROCK_MODEL_ID": "deepseek.v3.2"}), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=Dynamo()), \
             mock.patch("src.api_planes.contador_quota",
                        return_value=False) as cuota, \
             mock.patch("src.api_planes.redactar_menu") as redactar:
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)
        self.assertFalse(cuota.called)
        self.assertFalse(redactar.called)
        self.assertEqual(json.loads(respuesta["body"])["menu"]["nota"],
                         "sin narrativa")

    def test_cache_renarra_si_cambia_version_narrativa(self):
        plan_cacheado = {
            "todas": [{"estado": "optimo", "objetivo": "min_costo",
                       "alimentos": [], "nutrientes": {},
                       "costo_alimentos": 1.0, "costo_total": 1.0}],
            "narrada": 0,
            "nota_hash": api.hashlib.sha256(b"").hexdigest()[:12],
            "version_narrativa": "version-anterior",
            "version_plan": api.VERSION_PLAN,
            "alternativas": [],
            "menu": {"nota": "menu viejo"},
        }
        cacheada = {"canasta": json.dumps(plan_cacheado),
                    "expires_at": 9999999999}

        class Tabla:
            def get_item(self, Key):
                if Key["pk"].startswith("CACHE#"):
                    return {"Item": cacheada}
                return {}

            def put_item(self, Item):
                pass

        class Dynamo:
            def Table(self, nombre):
                return Tabla()

        evento = {"body": json.dumps(TRIGGER_PLAN)}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value={**CONFIG_PLAN,
                                      "BEDROCK_MODEL_ID": "deepseek.v3.2"}), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=Dynamo()), \
             mock.patch("src.api_planes.contador_quota",
                        return_value=True), \
             mock.patch("src.api_planes.renarrar_alternativa",
                        return_value={"statusCode": 200,
                                      "body": json.dumps({
                                          "menu": {"nota": "menu nuevo"}})}) as renarrar:
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 200)
        self.assertTrue(renarrar.called)
        self.assertEqual(json.loads(respuesta["body"])["menu"]["nota"],
                         "menu nuevo")

    def test_renarrar_consume_cuota(self):
        plan_cacheado = {
            "todas": [{"estado": "optimo", "objetivo": "min_costo",
                       "alimentos": [], "nutrientes": {},
                       "costo_alimentos": 1.0, "costo_total": 1.0}],
            "narrada": 0, "nota_hash": "x", "alternativas": [],
        }
        cacheada = {"canasta": json.dumps(plan_cacheado),
                    "expires_at": 9999999999}

        class Tabla:
            def get_item(self, Key):
                if Key["pk"].startswith("CACHE#"):
                    return {"Item": cacheada}
                return {}

        class Dynamo:
            def Table(self, nombre):
                return Tabla()

        evento = {"body": json.dumps({
            **TRIGGER_PLAN, "reintentar_narrativa": True})}
        with mock.patch("src.api_planes.cargar_configuracion",
                        return_value={**CONFIG_PLAN,
                                      "BEDROCK_MODEL_ID": "deepseek.v3.2"}), \
             mock.patch("src.api_planes.boto3.resource",
                        return_value=Dynamo()), \
             mock.patch("src.api_planes.contador_quota",
                        return_value=False) as cuota:
            respuesta = api.plan(evento, None)
        self.assertEqual(respuesta["statusCode"], 429)
        self.assertTrue(cuota.called)


class PruebasConsistenciaCacheYSeguridad(unittest.TestCase):
    def test_misma_clave_y_mismos_limites_en_bucket(self):
        from src.validador_trigger import validar
        from src.requerimientos import cargar_configuracion
        from src.cache_planes import bucket_requerimiento

        base = {"edad": 30, "sexo": "varon", "estatura_cm": 170.0,
                "actividad": "moderado"}
        resultados = []
        for peso in (70.0, 70.1, 70.6):
            revision = validar({"persona": {**base, "peso_kg": peso},
                                "objetivo": {"tipo": "min_costo"}})
            req_sem = requerimientos_semanales(
                revision["requerimientos"], 7)
            req_dia_bucket = {
                n: bucket_requerimiento(v / 7)
                for n, v in req_sem.items()}
            req_bucket = {n: round(req_dia_bucket[n] * 7, 2)
                          for n in req_sem}
            pisos, techos = derivar_pisos_y_techos(
                req_dia_bucket, cargar_configuracion(), 7)
            clave = clave_plan(
                req_sem, "min_costo", {}, (), "2026-12-28", 7,
                pisos_minimos=pisos, techos=techos)
            resultados.append((req_bucket, pisos, techos, clave))
        for resultado in resultados[1:]:
            self.assertEqual(resultado, resultados[0])
        req_base = requerimientos_semanales(
            validar({"persona": {**base, "peso_kg": 70.0},
                     "objetivo": {"tipo": "min_costo"}})
            ["requerimientos"], 7)
        otra_clave = clave_plan(
            req_base, "min_costo", {}, (), "2026-12-28", 7,
            pisos_minimos={"kcal": 1.0}, techos={"proteina": 1.0})
        self.assertNotEqual(otra_clave, resultados[0][3])

    def test_leer_nutri_lote_trocea_y_reintenta_con_espera(self):
        from src.api_planes import _leer_nutri_lote

        alimentos = [{"nombre": f"Alimento {i}"} for i in range(150)]

        class Cliente:
            def __init__(self):
                self.lotes = []
                self.primero = True

            def batch_get_item(self, RequestItems):
                nombre = next(iter(RequestItems))
                claves = RequestItems[nombre]["Keys"]
                self.lotes.append(list(claves))
                claves_altas = [
                    {campo: valor.get("S") for campo, valor in k.items()}
                    for k in claves]
                if self.primero:
                    self.primero = False
                    return {
                        "Responses": {nombre: [
                            {"pk": k["pk"], "fecha": "actual",
                             "composicion": {"kcal": 1.0}}
                            for k in claves_altas[1:]]},
                        "UnprocessedKeys": {nombre: {
                            "Keys": claves[:1]}},
                    }
                return {"Responses": {nombre: [
                    {"pk": k["pk"], "fecha": "actual",
                     "composicion": {"kcal": 1.0}}
                    for k in claves_altas]}}

        class Tabla:
            name = "tabla"

            def __init__(self):
                self.meta = type("Meta", (), {"client": Cliente()})()

        tabla = Tabla()
        with mock.patch("src.api_planes.time.sleep") as dormir:
            salida = _leer_nutri_lote(tabla, alimentos)
        self.assertEqual(len(salida), 150)
        self.assertTrue(dormir.called)
        self.assertTrue(all(len(lote) <= 100 for lote in tabla.meta.client.lotes))
        pks = {k["pk"].get("S") if isinstance(k["pk"], dict) else k["pk"]
               for lote in tabla.meta.client.lotes for k in lote}
        self.assertEqual(len(pks), 150)

    def test_precios_usan_batch_y_no_consultan_por_alimento(self):
        from src.api_planes import listar_precios

        base = api.cargar_catalogo_alimentos()

        class Cliente:
            def __init__(self):
                self.lotes = []

            def batch_get_item(self, RequestItems):
                nombre_tabla = next(iter(RequestItems))
                claves = RequestItems[nombre_tabla]["Keys"]
                self.lotes.append(list(claves))
                respuesta = []
                for clave in claves:
                    pk = clave["pk"].get("S")
                    if pk and pk.startswith("PRICE#"):
                        respuesta.append({
                            "pk": pk, "fecha": "actual",
                            "fecha_precio": "2026-12-25",
                            "precio_min": "4.20", "precio_max": "4.90",
                            "precio_mediana": "4.50", "fuente": "plazavea",
                            "unidad": "kg"})
                return {"Responses": {nombre_tabla: respuesta}}

        class Tabla:
            name = "tabla"

            def __init__(self):
                self.meta = type("Meta", (), {"client": Cliente()})()

            def query(self, **kwargs):
                pk = kwargs["ExpressionAttributeValues"][":pk"]
                if pk.startswith("PRICE#"):
                    raise AssertionError("no debe consultar PRICE#")
                return {"Items": []}

        class Dynamo:
            def __init__(self, tabla):
                self.tabla = tabla

            def Table(self, nombre_tabla):
                return self.tabla

        tabla = Tabla()
        datos = listar_precios(Dynamo(tabla), "tabla")
        self.assertEqual(datos["version_datos"], "2026-12-25")
        self.assertEqual(len(datos["precios"]), len(base))
        lotes_precio = [lote for lote in tabla.meta.client.lotes
                        if lote and lote[0]["pk"].get("S", "").startswith(
                            "PRICE#")]
        self.assertEqual(len(lotes_precio), 1)
        self.assertEqual(len(lotes_precio[0]), len(base))
        self.assertTrue(all(len(lote) <= 100
                            for lote in tabla.meta.client.lotes))
        tabla2 = Tabla()
        alimentos, _, _ = construir_alimentos(
            None, None, base, tabla=tabla2)
        completos = sum(
            1 for e in base
            if all(v is not None for v in e["nutrientes"].values()))
        self.assertEqual(len(alimentos), completos)
        self.assertTrue(all(not (
            lote and lote[0]["pk"].get("S", "").startswith("PRICE#")
            and len(lote) > 100) for lote in tabla2.meta.client.lotes))

    def test_precios_completa_faltantes_con_items_heredados(self):
        from src.api_planes import _leer_precios_lote

        class Cliente:
            def batch_get_item(self, RequestItems):
                nombre_tabla = next(iter(RequestItems))
                return {"Responses": {nombre_tabla: [{
                    "pk": "PRICE#Arroz grano blanco", "fecha": "actual",
                    "fecha_precio": "2026-12-25", "precio_min": "4.50",
                    "unidad": "kg"}]}}

        class Tabla:
            name = "tabla"

            def __init__(self):
                self.meta = type("Meta", (), {"client": Cliente()})()
                self.consultas = []

            def query(self, **kwargs):
                pk = kwargs["ExpressionAttributeValues"][":pk"]
                self.consultas.append(pk)
                return {"Items": [{
                    "pk": pk, "fecha": "2026-12-24",
                    "precio_min": "18.0", "unidad": "kg"}]}

        tabla = Tabla()
        items = _leer_precios_lote(
            tabla, ["PRICE#Arroz grano blanco", "PRICE#Queso fresco"])
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["fecha"], "actual")
        self.assertEqual(items[1]["precio_min"], "18.0")
        self.assertEqual(tabla.consultas, ["PRICE#Queso fresco"])

if __name__ == "__main__":
    unittest.main()
