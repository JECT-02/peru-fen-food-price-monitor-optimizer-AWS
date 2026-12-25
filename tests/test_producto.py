import unittest

from src.cache_planes import clave_plan, bucket
from src.retrieval import filtrar_por_ingredientes
from src.validador_menu import validar_menu

CANASTA = {
    "alimentos": [
        {"nombre": "Arroz grano blanco", "gramos": 1500},
        {"nombre": "Pollo eviscerado", "gramos": 800},
        {"nombre": "Zanahoria", "gramos": 400},
    ]
}

RECETAS = [
    {"nombre": "Arroz con pollo", "ingredientes": {
        "Arroz grano blanco": 500, "Pollo eviscerado": 600}},
    {"nombre": "Sopa extrana", "ingredientes": {
        "Chirimoya": 300, "Carambola": 200}},
]


class PruebasProducto(unittest.TestCase):
    def test_retrieval_filtro_minimo(self):
        resultado = filtrar_por_ingredientes(RECETAS, CANASTA["alimentos"],
                                             minimo=2)
        self.assertEqual([r["nombre"] for r in resultado], ["Arroz con pollo"])

    def test_retrieval_sin_coincidencias(self):
        self.assertEqual(filtrar_por_ingredientes(RECETAS, [], minimo=1), [])

    def test_bucket_redondea_y_difiere_del_valor_exacto(self):
        valuado = bucket(50022.0, 0.07)
        self.assertNotEqual(valuado, 50022.0)
        self.assertLess(abs(valuado - 50022.0) / 50022.0, 0.08)
        self.assertEqual(bucket(50022.0, 0.07), valuado)

    def test_clave_plan_determinista_y_orden_alergias(self):
        base = dict(requerimientos={"kcal": 50022.0, "proteina": 929.95},
                    objetivo="min_costo", metas={},
                    presupuesto=200.0,
                    alergias=("pollo", "huevo"), version_precios="2026-12-21",
                    dias=7)
        primera = clave_plan(**base)
        con_orden = clave_plan(**{**base, "alergias": ("huevo", "pollo")})
        self.assertEqual(primera, con_orden)

    def test_clave_plan_cambia_con_objetivo_y_metas(self):
        base = dict(requerimientos={"kcal": 14000.0}, objetivo="min_costo",
                    metas={}, presupuesto=200.0, alergias=(),
                    version_precios="2026-12-21", dias=7)
        con_meta = clave_plan(**{**base, "metas": {"proteina": (">=", 1078.0)}})
        con_objetivo = clave_plan(**{**base, "objetivo": "max_proteina"})
        con_dias = clave_plan(**{**base, "dias": 5})
        simple = clave_plan(**base)
        self.assertNotEqual(simple, con_meta)
        self.assertNotEqual(simple, con_objetivo)
        self.assertNotEqual(simple, con_dias)

    def test_validador_rechaza_ingrediente_fuera_del_solver(self):
        menu = {"dias": [{"comidas": [{"ingredientes": {
            "Arroz grano blanco": 500, "Chirimoya": 100}}]}]}
        revision = validar_menu(menu, CANASTA, [])
        self.assertFalse(revision["valido"])

    def test_validador_acepta_gramos_de_canasta(self):
        menu = {"dias": [{"comidas": [{"ingredientes": {
            "Arroz grano blanco": 1400, "Pollo eviscerado": 700}}]}]}
        revision = validar_menu(menu, CANASTA, [])
        self.assertTrue(revision["valido"])

    def test_validador_rechaza_exceso_de_gramos(self):
        menu = {"dias": [{"comidas": [{"ingredientes": {
            "Arroz grano blanco": 90000}}]}]}
        revision = validar_menu(menu, CANASTA, [])
        self.assertFalse(revision["valido"])


if __name__ == "__main__":
    unittest.main()
