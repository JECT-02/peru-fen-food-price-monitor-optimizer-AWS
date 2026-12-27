import json
import unittest
from unittest import mock

import src.api_planes as api
from src.api_planes import (
    construir_alimentos,
    derivar_pisos_y_techos,
    escala_temporal,
    ids_excluidos,
    metas_semanales,
    presupuesto_del_horizonte,
    requerimientos_semanales,
)
from src.cache_planes import FACTOR_BUCKET, bucket, clave_plan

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

    def test_presupuesto_se_escala_al_horizonte(self):
        self.assertEqual(presupuesto_del_horizonte(140.0, 7), 140.0)
        self.assertEqual(presupuesto_del_horizonte(140.0, 3), 60.0)
        self.assertIsNone(presupuesto_del_horizonte(None, 7))

    def test_ids_excluidos_por_alergia_y_grupo(self):
        alimentos = [
            {"id": 1, "nombre": "Arroz grano blanco",
             "grupo": "Cereales y derivados"},
            {"id": 2, "nombre": "Queso fresco", "grupo": "Lacteos y huevos"},
            {"id": 3, "nombre": "Atun en aceite", "grupo": "Carnes y pescados"},
        ]
        ids = ids_excluidos(alimentos, ("queso",), ("carnes",))
        self.assertEqual(ids, (2, 3))

    def test_ids_excluidos_sin_coincidencias(self):
        alimentos = [{"id": 1, "nombre": "Arroz grano blanco",
                      "grupo": "Cereales y derivados"}]
        self.assertEqual(ids_excluidos(alimentos, ("man",), ("gluten",)), ())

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
        self.assertEqual(len(dynamo.tabla.items), 1)
        self.assertIn("expires_at", dynamo.tabla.items[0])
        llamada = resolver.call_args
        self.assertEqual(llamada.kwargs["presupuesto"],
                         bucket(200.0, FACTOR_BUCKET))

    def test_clave_de_cache_agrupa_mismo_bucket_y_tildes(self):
        base = {"kcal": 17549.7, "proteina": 392.0}
        vecino = {"kcal": 17549.7 + 1.0, "proteina": 392.0}
        self.assertEqual(bucket(base["kcal"], FACTOR_BUCKET),
                         bucket(vecino["kcal"], FACTOR_BUCKET))
        argumentos = dict(
            objetivo="min_costo",
            metas={"proteina": (">=", 1078.0)},
            presupuesto=200.0,
            alergias=("mani",), version_precios="2026-12-27", dias=7,
        )
        self.assertEqual(clave_plan(base, **argumentos),
                         clave_plan(vecino, **argumentos))
        self.assertEqual(
            clave_plan(base, **{**argumentos, "alergias": ("Maní",)}),
            clave_plan(base, **argumentos))


if __name__ == "__main__":
    unittest.main()
