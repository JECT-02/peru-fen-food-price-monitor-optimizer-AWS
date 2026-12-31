import unittest

from src.cache_planes import clave_plan, bucket
from src.retrieval import filtrar_por_ingredientes
from src.validador_menu import validar_menu

CANASTA = {
    "alimentos": [
        {"nombre": "Arroz grano blanco", "gramos": 1500},
        {"nombre": "Pollo entero", "gramos": 800},
        {"nombre": "Zanahoria", "gramos": 400},
    ]
}

RECETAS = [
    {"nombre": "Arroz con pollo", "ingredientes": {
        "Arroz grano blanco": 500, "Pollo entero": 600}},
    {"nombre": "Sopa extrana", "ingredientes": {
        "Chirimoya": 300, "Carambola": 200}},
]


def plato(nombre, ingredientes, pasos=None):
    return {
        "nombre": nombre,
        "ingredientes": ingredientes,
        "pasos": pasos if pasos is not None else ["Cocinar y servir"],
    }


class PruebasProducto(unittest.TestCase):
    def test_retrieval_filtro_minimo(self):
        resultado = filtrar_por_ingredientes(RECETAS, CANASTA["alimentos"],
                                             minimo=2)
        self.assertEqual([r["nombre"] for r in resultado], ["Arroz con pollo"])

    def test_retrieval_sin_coincidencias(self):
        self.assertEqual(filtrar_por_ingredientes(RECETAS, [], minimo=1), [])

    def test_retrieval_prioriza_recetas_con_pasos(self):
        recetas = [
            {"nombre": "Sin pasos", "ingredientes": {
                "Arroz grano blanco": 500, "Pollo entero": 300}},
            {"nombre": "Con pasos", "pasos": "Cocer arroz y dorar pollo.",
             "ingredientes": {
                "Arroz grano blanco": 500, "Pollo entero": 300}},
        ]
        resultado = filtrar_por_ingredientes(
            recetas, CANASTA["alimentos"], minimo=2)
        self.assertEqual([r["nombre"] for r in resultado],
                         ["Con pasos", "Sin pasos"])

    def test_prompt_de_menu_exige_pasos_concretos_y_margen(self):
        from src.prompts import MENU_SISTEMA
        self.assertIn("nombre real del plato", MENU_SISTEMA)
        self.assertIn("No agregues sal, ajo, aceite", MENU_SISTEMA)
        self.assertIn("sin anadirlos a 'ingredientes'", MENU_SISTEMA)
        self.assertIn("maximo 3 pasos por comida", MENU_SISTEMA)
        self.assertIn("peso en crudo", MENU_SISTEMA)
        self.assertIn("nunca los conviertas ni los presentes como peso cocido",
                      MENU_SISTEMA)
        self.assertIn("primer paso de cada comida debe indicar que los "
                      "ingredientes se pesan en crudo", MENU_SISTEMA)
        self.assertIn("pasos genericos", MENU_SISTEMA)
        self.assertIn("Sancochar", MENU_SISTEMA)
        self.assertIn("SENTIDO COMUN CULINARIO", MENU_SISTEMA)
        self.assertIn("comestible, apetecible y reconocible", MENU_SISTEMA)
        self.assertIn("cocina casera peruana o latinoamericana", MENU_SISTEMA)
        self.assertIn("No escribas estas preguntas", MENU_SISTEMA)
        self.assertIn("PRIORIDAD ALTA", MENU_SISTEMA)
        self.assertIn("ensaladas dulces", MENU_SISTEMA)
        self.assertIn("nunca mezcles legumbres con fruta", MENU_SISTEMA)
        self.assertIn("nunca mezclada en un bol", MENU_SISTEMA)
        self.assertIn("nunca se mezcla dentro de un guiso", MENU_SISTEMA)
        self.assertIn("carbohidratos ligeros, de bajo aporte calorico",
                      MENU_SISTEMA)
        self.assertIn("proteinas con carbohidratos saciantes o de rapida "
                      "preparacion", MENU_SISTEMA)
        self.assertIn("si el reparto asigna fruta junto a carnes o pescados",
                      MENU_SISTEMA)
        self.assertIn("evitar queso con sandia", MENU_SISTEMA)
        self.assertIn("exactamente los mismos ingredientes", MENU_SISTEMA)
        self.assertIn("mismo nombre de plato y los mismos pasos",
                      MENU_SISTEMA)
        self.assertIn("Cocina siempre carnes", MENU_SISTEMA)

    def test_bucket_redondea_y_difiere_del_valor_exacto(self):
        valuado = bucket(50022.0, 0.07)
        self.assertNotEqual(valuado, 50022.0)
        self.assertLess(abs(valuado - 50022.0) / 50022.0, 0.08)
        self.assertEqual(bucket(50022.0, 0.07), valuado)

    def test_clave_plan_determinista_y_orden_alergias(self):
        base = dict(requerimientos={"kcal": 50022.0, "proteina": 929.95},
                    objetivo="min_costo", metas={},
                    alergias=("pollo", "huevo"), version_precios="2026-12-21",
                    dias=7)
        primera = clave_plan(**base)
        con_orden = clave_plan(**{**base, "alergias": ("huevo", "pollo")})
        self.assertEqual(primera, con_orden)

    def test_clave_plan_cambia_con_objetivo_y_metas(self):
        base = dict(requerimientos={"kcal": 14000.0}, objetivo="min_costo",
                    metas={}, alergias=(),
                    version_precios="2026-12-21", dias=7)
        con_meta = clave_plan(**{**base, "metas": {"proteina": (">=", 1078.0)}})
        con_objetivo = clave_plan(**{**base, "objetivo": "max_proteina"})
        con_dias = clave_plan(**{**base, "dias": 5})
        simple = clave_plan(**base)
        self.assertNotEqual(simple, con_meta)
        self.assertNotEqual(simple, con_objetivo)
        self.assertNotEqual(simple, con_dias)

    def test_validador_rechaza_ingrediente_fuera_del_solver(self):
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1500, "Pollo entero": 800,
            "Zanahoria": 400, "Chirimoya": 100})]}]}
        revision = validar_menu(menu, CANASTA, [])
        self.assertFalse(revision["valido"])

    def test_validador_acepta_gramos_de_canasta(self):
        menu = {"dias": [{"comidas": [plato("Menu", {
            "Arroz grano blanco": 1500, "Pollo entero": 800,
            "Zanahoria": 400})]}]}
        revision = validar_menu(menu, CANASTA, [])
        self.assertTrue(revision["valido"], revision["problemas"])

    def test_validador_rechaza_exceso_de_gramos(self):
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 90000, "Pollo entero": 800,
            "Zanahoria": 400})]}]}
        revision = validar_menu(menu, CANASTA, [])
        self.assertFalse(revision["valido"])

    def test_validador_rechaza_omitir_gramos_de_la_canasta(self):
        menu = {"dias": [{"comidas": [plato("Menu", {
            "Arroz grano blanco": 1500, "Pollo entero": 800,
            "Zanahoria": 200})]}]}
        revision = validar_menu(menu, CANASTA, [])
        self.assertFalse(revision["valido"])
        self.assertTrue(any("Zanahoria" in p for p in revision["problemas"]))

    def test_validador_recalcula_costo_y_nutrientes(self):
        canasta = {
            "costo_alimentos": 4.0,
            "nutrientes": {"kcal": 3650.0, "proteina": 73.0},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004,
                 "nutrientes": {"kcal": 365, "proteina": 7.3},
                 "desperdicio": 0.0},
            ],
        }
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000})]}]}
        revision = validar_menu(menu, canasta, [])
        self.assertTrue(revision["valido"], revision["problemas"])
        self.assertEqual(revision["costo_menu"], 4.0)
        self.assertEqual(revision["nutrientes_menu"]["kcal"], 3650.0)
        self.assertEqual(revision["nutrientes_menu"]["proteina"], 73.0)

    def test_validador_rechaza_menu_que_declara_cifras(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000}, pasos=["Hervir"])]}]}
        menu["dias"][0]["comidas"][0]["kcal"] = 999
        revision = validar_menu(menu, canasta, [])
        self.assertFalse(revision["valido"])
        self.assertTrue(any("invento" in p for p in revision["problemas"]))

    def test_validador_no_confunde_abarrotes_por_subcadena(self):
        from src.validador_menu import es_abarrote
        for nombre in ("salmon", "salchicha", "ensalada", "salsa"):
            with self.subTest(nombre=nombre):
                self.assertFalse(es_abarrote(nombre))
        for nombre in ("sal", "pimienta", "ajo", "ajo en polvo", "aceite",
                       "agua", "caldo"):
            with self.subTest(nombre=nombre):
                self.assertTrue(es_abarrote(nombre))
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        for inventado in ("salmon", "salchicha", "ensalada"):
            with self.subTest(inventado=inventado):
                menu = {"dias": [{"comidas": [plato("Arroz", {
                    "Arroz grano blanco": 1000, inventado: 100})]}]}
                revision = validar_menu(menu, canasta, [])
                self.assertFalse(revision["valido"])

    def test_validador_rechaza_cifras_inventadas_en_menu_y_dia(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        base = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000})]}]}
        for ubicacion in ("menu", "dia"):
            with self.subTest(ubicacion=ubicacion):
                menu = {"dias": [{"comidas": [plato("Arroz", {
                    "Arroz grano blanco": 1000})]}]}
                if ubicacion == "menu":
                    menu["costo_total"] = 4.0
                else:
                    menu["dias"][0]["nutrientes"] = {"kcal": 3650}
                revision = validar_menu(menu, canasta, [])
                self.assertFalse(revision["valido"])
                self.assertTrue(any("invento" in p
                                    for p in revision["problemas"]))
        for clave in ("costo_alimentos", "precio", "precio_total",
                      "costo_por_gramo", "total_calorias", "kcal_totales"):
            menu = {"dias": [{"comidas": [plato("Arroz", {
                "Arroz grano blanco": 1000})]}]}
            menu[clave] = 999
            self.assertFalse(validar_menu(menu, canasta, [])["valido"])
        self.assertTrue(validar_menu(base, canasta, [])["valido"])

    def test_validador_permite_abarrotes_con_tope(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000, "sal": 10})]}]}
        revision = validar_menu(menu, canasta, [])
        self.assertTrue(revision["valido"], revision["problemas"])
        menu_excesivo = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000, "sal": 500})]}]}
        revision = validar_menu(menu_excesivo, canasta, [])
        self.assertFalse(revision["valido"])
        menu_repartido = {"dias": [{"comidas": [
            plato("Arroz", {"Arroz grano blanco": 500, "sal": 60}),
            plato("Arroz dos", {"Arroz grano blanco": 500, "pimienta": 60}),
        ]}]}
        revision = validar_menu(menu_repartido, canasta, [])
        self.assertFalse(revision["valido"])

    def test_validador_aplica_desperdicio_al_recalcular_nutrientes(self):
        canasta = {
            "costo_alimentos": 10.0,
            "nutrientes": {"kcal": 660.0},
            "alimentos": [
                {"nombre": "Pollo entero", "gramos": 1000,
                 "precio_por_gramo": 0.01,
                 "nutrientes": {"kcal": 100},
                 "desperdicio": 0.34},
            ],
        }
        menu = {"dias": [{"comidas": [plato("Pollo", {
            "Pollo entero": 1000})]}]}
        revision = validar_menu(menu, canasta, [])
        self.assertTrue(revision["valido"], revision["problemas"])
        self.assertAlmostEqual(revision["nutrientes_menu"]["kcal"], 660.0,
                               places=2)

    def test_validador_solo_revisa_recetas_usadas(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        receta = {"nombre": "Arroz con pollo",
                  "ingredientes": ["Arroz grano blanco", "Pollo entero"]}
        menu = {"dias": [{"comidas": [plato("Arroz con pollo", {
            "Arroz grano blanco": 1000})]}]}
        usada = validar_menu(menu, canasta, [receta])
        self.assertFalse(usada["valido"])
        otro_menu = {"dias": [{"comidas": [plato("Arroz blanco", {
            "Arroz grano blanco": 1000})]}]}
        no_usada = validar_menu(otro_menu, canasta, [receta])
        self.assertTrue(no_usada["valido"], no_usada["problemas"])

    def test_validador_rechaza_horizonte_y_exceso_acumulado(self):
        canasta = {
            "dias": 7,
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        menu_un_dia = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000})]}]}
        revision = validar_menu(menu_un_dia, canasta, [])
        self.assertFalse(revision["valido"])
        self.assertTrue(any("dias" in p for p in revision["problemas"]))
        menu_excedido = {"dias": [
            {"comidas": [plato("Uno", {"Arroz grano blanco": 700})]}
            for _ in range(1)
        ]}
        menu_excedido["dias"] = [{"comidas": [
            plato("Uno", {"Arroz grano blanco": 700}),
            plato("Dos", {"Arroz grano blanco": 700}),
        ]} for _ in range(7)]
        menu_excedido["dias"][0]["comidas"].append(
            plato("Tres", {"Arroz grano blanco": 700}))
        revision = validar_menu(menu_excedido, canasta, [])
        self.assertFalse(revision["valido"])
        self.assertTrue(any("excede" in p for p in revision["problemas"]))

    def test_validador_rechaza_gramos_nan(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {"kcal": 365},
                 "desperdicio": 0.0},
            ],
        }
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": float("nan")})]}]}
        revision = validar_menu(menu, canasta, [])
        self.assertFalse(revision["valido"])

    def test_validador_rechaza_gramos_booleanos(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000, "sal": True})]}]}
        revision = validar_menu(menu, canasta, [])
        self.assertFalse(revision["valido"])

    def test_validador_rechaza_nombre_de_plato_vacio(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        menu = {"dias": [{"comidas": [plato(" ", {
            "Arroz grano blanco": 1000})]}]}
        revision = validar_menu(menu, canasta, [])
        self.assertFalse(revision["valido"])
        self.assertTrue(any("nombre de plato" in p
                            for p in revision["problemas"]))

    def test_validador_rechaza_pasos_invalidos_o_ausentes(self):
        canasta = {
            "costo_alimentos": 4.0, "nutrientes": {},
            "alimentos": [
                {"nombre": "Arroz grano blanco", "gramos": 1000,
                 "precio_por_gramo": 0.004, "nutrientes": {},
                 "desperdicio": 0.0},
            ],
        }
        menu = {"dias": [{"comidas": [plato("Arroz", {
            "Arroz grano blanco": 1000}, pasos="hervir")]}]}
        revision = validar_menu(menu, canasta, [])
        self.assertFalse(revision["valido"])
        sin_pasos = {"dias": [{"comidas": [{
            "nombre": "Arroz",
            "ingredientes": {"Arroz grano blanco": 1000}}]}]}
        revision = validar_menu(sin_pasos, canasta, [])
        self.assertFalse(revision["valido"])


if __name__ == "__main__":
    unittest.main()
