import json
import unittest
from unittest.mock import MagicMock, patch

from src.api_planes import renarrar_alternativa

CLAVE = "abc"
CACHEADA = {"canasta": json.dumps({"narrada": 0}), "expires_at": 9999}

ALIMENTO = {"nombre": "Arroz grano blanco", "gramos": 1500.0, "costo": 6.0}


def plan_cacheado(narrada):
    todas = [
        {"estado": "optimo", "objetivo": "min_costo",
         "costo_alimentos": 44.0, "costo_total": 54.0,
         "alimentos": [ALIMENTO], "nutrientes": {}, "margen_abarrote": 10.0},
        {"estado": "alternativa_1", "objetivo": "min_costo",
         "costo_alimentos": 47.0, "costo_total": 57.0,
         "alimentos": [ALIMENTO], "nutrientes": {}, "margen_abarrote": 10.0},
        {"estado": "alternativa_2", "objetivo": "min_costo",
         "costo_alimentos": 48.0, "costo_total": 58.0,
         "alimentos": [ALIMENTO], "nutrientes": {}, "margen_abarrote": 10.0},
    ]
    return {
        "todas": json.loads(json.dumps(todas)),
        "narrada": narrada,
        "alternativas": [a for i, a in enumerate(todas) if i != narrada],
        "estado": todas[narrada]["estado"],
        "costo_alimentos": todas[narrada]["costo_alimentos"],
        "costo_total": todas[narrada]["costo_total"],
        "alimentos": todas[narrada]["alimentos"],
        "nutrientes": {},
        "margen_abarrote": 10.0,
        "menu": {"nota": "anterior"},
    }


class TablaFalsa:
    def __init__(self):
        self.items = []

    def put_item(self, Item):
        self.items.append(Item)


class PruebasRenarrar(unittest.TestCase):
    def ejecutar(self, narrar, narrada_previa):
        tabla = TablaFalsa()
        cacheado = plan_cacheado(narrada_previa)
        with patch("src.api_planes.redactar_menu",
                   return_value={"dias": []}), \
             patch("src.api_planes.filtrar_por_ingredientes",
                   return_value=[]), \
             patch("src.api_planes.cargar_recetario", return_value=[]):
            respuesta = renarrar_alternativa(
                {}, tabla, CLAVE, CACHEADA, cacheado, narrar,
                "sin picante", "notahash")
        cuerpo = json.loads(respuesta["body"])
        return cuerpo, tabla

    def test_mapea_el_indice_completo_sin_perder_alternativas(self):
        cuerpo, _ = self.ejecutar(2, 0)
        self.assertEqual(cuerpo["narrada"], 2)
        self.assertEqual(cuerpo["estado"], "alternativa_2")
        indices_restantes = sorted(
            cuerpo["alternativas"].index(a)
            for a in cuerpo["alternativas"])
        self.assertEqual(len(cuerpo["alternativas"]), 2)
        estados = [a["estado"] for a in cuerpo["alternativas"]]
        self.assertEqual(estados, ["optimo", "alternativa_1"])

    def test_vuelve_a_la_optima_tras_otra_eleccion(self):
        cuerpo, _ = self.ejecutar(0, 1)
        self.assertEqual(cuerpo["narrada"], 0)
        self.assertEqual(cuerpo["estado"], "optimo")
        estados = [a["estado"] for a in cuerpo["alternativas"]]
        self.assertEqual(estados, ["alternativa_1", "alternativa_2"])

    def test_la_nueva_elegida_carrya_el_menu_y_el_cache_se_reescribe(self):
        cuerpo, tabla = self.ejecutar(1, 0)
        self.assertEqual(cuerpo["menu"], {"dias": []})
        self.assertEqual(len(tabla.items), 1)
        cacheado = json.loads(tabla.items[0]["canasta"])
        self.assertEqual(cacheado["narrada"], 1)
        self.assertEqual(len(cacheado["todas"]), 3)

    def test_indice_fuera_de_rango_devuelve_el_cache(self):
        cuerpo, tabla = self.ejecutar(7, 0)
        self.assertEqual(cuerpo["narrada"], 0)
        self.assertEqual(tabla.items, [])


if __name__ == "__main__":
    unittest.main()
