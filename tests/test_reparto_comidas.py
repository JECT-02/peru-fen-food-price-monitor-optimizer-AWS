import unittest

from src.reparto_comidas import (
    cargar_familias,
    es_preferencia_ligera,
    es_preferencia_mismo_desayuno_almuerzo,
    es_preferencia_rapida,
    menu_determinista,
    normalizar,
    repartir_comidas,
)
from src.validador_menu import validar_menu

CANASTA = {
    "dias": 7,
    "alimentos": [
        {"nombre": "Papa blanca", "gramos": 1600.0},
        {"nombre": "Pan de molde", "gramos": 1500.0},
        {"nombre": "Frejol castilla", "gramos": 700.0},
        {"nombre": "Pechuga de pollo", "gramos": 2200.0},
        {"nombre": "Queso fresco", "gramos": 560.0},
        {"nombre": "Sandia", "gramos": 1000.0},
        {"nombre": "Tomate", "gramos": 400.0},
        {"nombre": "Zanahoria", "gramos": 200.0},
        {"nombre": "Brocoli", "gramos": 200.0},
        {"nombre": "Azucar comercial", "gramos": 100.0},
    ],
}


class PruebasRepartoComidas(unittest.TestCase):
    def test_reparto_simple_por_familia_y_suma_diaria(self):
        familias = cargar_familias()
        comidas = repartir_comidas(CANASTA, familias)
        self.assertEqual([c["nombre"] for c in comidas],
                         ["Desayuno", "Almuerzo", "Cena"])
        for comida in comidas:
            self.assertLessEqual(len(comida["ingredientes"]), 5)
            familias_comida = [
                familias.get(normalizar(nombre))
                for nombre in comida["ingredientes"]
            ]
            almidones = [f for f in familias_comida
                         if f in ("tuberculos", "cereales")]
            self.assertLessEqual(len(almidones), 1, comida["nombre"])
            proteinas = [f for f in familias_comida
                         if f in ("proteina_animal", "lacteos_huevos",
                                  "legumbres")]
            self.assertLessEqual(len(proteinas), 1, comida["nombre"])
        diarios = {}
        for comida in comidas:
            for nombre, gramos in comida["ingredientes"].items():
                self.assertNotIn(nombre, diarios)
                diarios[nombre] = gramos
        for alimento in CANASTA["alimentos"]:
            self.assertEqual(
                diarios[alimento["nombre"]],
                round(alimento["gramos"] / 7, 1))

    def test_familias_cubren_alimentos_fuera_de_ranuras(self):
        familias = cargar_familias()
        self.assertEqual(familias.get(normalizar("Palta fuerte")), "frutas")
        self.assertEqual(
            familias.get(normalizar("Pescado bonito")), "proteina_animal")
        self.assertEqual(familias.get(normalizar("Huevos")), "lacteos_huevos")
        self.assertEqual(familias.get(normalizar("Azucar rubia")),
                         "grasas_azucares")

    def test_menu_determinista_pasa_validacion_con_reparto(self):
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(CANASTA, reparto)
        self.assertEqual(len(menu["dias"]), 7)
        revision = validar_menu(
            menu, CANASTA, [], reparto=reparto)
        self.assertTrue(revision["valido"], revision["problemas"])

    def test_validador_rechaza_comida_fuera_del_reparto(self):
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(CANASTA, reparto)
        for dia in menu["dias"]:
            comidas = dia["comidas"]
            nombre = next(iter(comidas[0]["ingredientes"]))
            gramos = comidas[0]["ingredientes"].pop(nombre)
            comidas[1]["ingredientes"][nombre] = gramos
        revision = validar_menu(menu, CANASTA, [], reparto=reparto)
        self.assertFalse(revision["valido"])
        self.assertTrue(any("reparto" in p for p in revision["problemas"]))

    def test_validador_rechaza_gramos_por_comida_distintos(self):
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(CANASTA, reparto)
        for dia in menu["dias"]:
            ingredientes = dia["comidas"][0]["ingredientes"]
            nombre = next(iter(ingredientes))
            ingredientes[nombre] = round(ingredientes[nombre] + 20.0, 1)
        revision = validar_menu(menu, CANASTA, [], reparto=reparto)
        self.assertFalse(revision["valido"])

    def test_validador_rechaza_mas_de_cuatro_pasos(self):
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(CANASTA, reparto)
        for dia in menu["dias"]:
            dia["comidas"][0]["pasos"] = [
                "Paso uno", "Paso dos", "Paso tres", "Paso cuatro",
                "Paso cinco",
            ]
        revision = validar_menu(menu, CANASTA, [], reparto=reparto)
        self.assertFalse(revision["valido"])

    def test_menu_determinista_usa_platos_y_pasos_concretos(self):
        menu = menu_determinista(CANASTA)
        comidas = menu["dias"][0]["comidas"]
        nombres = [comida["nombre"] for comida in comidas]
        for nombre in nombres:
            self.assertNotIn(nombre, {"Desayuno", "Almuerzo", "Cena"})
            self.assertIn(" con ", nombre)
        texto = " ".join(
            paso for comida in comidas for paso in comida["pasos"]
        ).lower()
        for tecnica in ("sancochar", "tostar", "cocer"):
            self.assertIn(tecnica, texto)
        self.assertNotIn("preparar ", texto)
        self.assertIn("desmenuzar", texto)
        for comida in comidas:
            pasos = " ".join(comida["pasos"]).lower()
            self.assertTrue(
                any(nombre.lower() in pasos
                    for nombre in comida["ingredientes"]),
                comida["pasos"])
            self.assertTrue(comida["pasos"][0].startswith(
                "Pesar los ingredientes en crudo antes de cocinar."))
            self.assertLessEqual(len(comida["pasos"]), 4)
            for paso in comida["pasos"]:
                self.assertNotEqual(paso.strip().lower(), "servir.")

    def test_validador_acepta_pasos_del_respaldo_con_peso_crudo(self):
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(CANASTA, reparto)
        revision = validar_menu(menu, CANASTA, [], reparto=reparto)
        self.assertTrue(revision["valido"], revision["problemas"])
        for comida in menu["dias"][0]["comidas"]:
            for paso in comida["pasos"]:
                self.assertLessEqual(len(paso.strip()), 240)

    def test_reparto_separa_fruta_de_legumbres_y_evita_platos_absurdos(self):
        canasta = {
            "dias": 7,
            "alimentos": [
                {"nombre": "Queso fresco", "gramos": 546.7},
                {"nombre": "Azucar comercial", "gramos": 108.5},
                {"nombre": "Palta fuerte", "gramos": 1216.6},
                {"nombre": "Pechuga de pavo", "gramos": 2020.2},
                {"nombre": "Fideos tallarin", "gramos": 1500.1},
                {"nombre": "Lechuga", "gramos": 49.7},
                {"nombre": "Tomate", "gramos": 212.8},
                {"nombre": "Sandia", "gramos": 1000.3},
                {"nombre": "Lenteja", "gramos": 770.0},
                {"nombre": "Papa blanca", "gramos": 3069.5},
                {"nombre": "Zanahoria", "gramos": 287.0},
            ],
        }
        reparto = repartir_comidas(canasta)
        por_nombre = {c["nombre"]: set(c["ingredientes"]) for c in reparto}
        self.assertIn("Sandia", por_nombre["Desayuno"])
        self.assertIn("Queso fresco", por_nombre["Desayuno"])
        self.assertIn("Pechuga de pavo", por_nombre["Almuerzo"])
        self.assertIn("Fideos tallarin", por_nombre["Almuerzo"])
        self.assertIn("Lenteja", por_nombre["Cena"])
        self.assertIn("Papa blanca", por_nombre["Cena"])
        self.assertIn("Palta fuerte", por_nombre["Almuerzo"])
        self.assertIn("Lechuga", por_nombre["Cena"])
        self.assertNotIn("Sandia", por_nombre["Almuerzo"])
        self.assertNotIn("Sandia", por_nombre["Cena"])
        self.assertNotIn("Lenteja", por_nombre["Desayuno"])
        menu = menu_determinista(canasta, reparto)
        nombres = " ".join(
            comida["nombre"].lower()
            for comida in menu["dias"][0]["comidas"])
        self.assertNotIn("ensalada dulce", nombres)
        self.assertNotIn("con lentejas y sandia", nombres)
        desayuno = menu["dias"][0]["comidas"][0]
        pasos_desayuno = " ".join(desayuno["pasos"]).lower()
        self.assertNotIn(" sal ", pasos_desayuno)
        self.assertNotIn("ensalada", desayuno["nombre"].lower())
        revision = validar_menu(menu, canasta, [], reparto=reparto)
        self.assertTrue(revision["valido"], revision["problemas"])

    def test_validador_rechaza_ensalada_con_fruta_queso_y_sal(self):
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(CANASTA, reparto)
        desayuno = menu["dias"][0]["comidas"][0]
        desayuno["nombre"] = "Ensalada de sandia con queso"
        desayuno["pasos"] = [
            "Pesar los ingredientes en crudo antes de cocinar.",
            "Mezclar la sandia con el azucar y el queso fresco.",
            "Agregar una pizca de sal.",
        ]
        revision = validar_menu(menu, CANASTA, [], reparto=reparto)
        self.assertFalse(revision["valido"])
        self.assertTrue(any("ensalada" in p for p in revision["problemas"]))
        self.assertTrue(any("por separado" in p for p in revision["problemas"]))
        self.assertTrue(any("sal" in p for p in revision["problemas"]))

    def test_validador_rechaza_cuatro_pasos_si_preferencia_es_rapida(self):
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(CANASTA, reparto)
        menu["dias"][0]["comidas"][0]["pasos"] = [
            "Pesar los ingredientes en crudo antes de cocinar.",
            "Tostar el pan.",
            "Cortar la sandia.",
            "Agregar el azucar.",
        ]
        self.assertTrue(validar_menu(
            menu, CANASTA, [], reparto=reparto)["valido"])
        revision = validar_menu(
            menu, CANASTA, [], reparto=reparto,
            nota_redaccion="muy rapido y simple")
        self.assertFalse(revision["valido"])
        self.assertTrue(any("maximo 3 pasos" in p
                            for p in revision["problemas"]))
        menu["dias"][0]["comidas"][0]["pasos"] = [
            "Pesar los ingredientes en crudo antes de cocinar.",
            "Hornear el pan.",
            "Servir.",
        ]
        revision = validar_menu(
            menu, CANASTA, [], reparto=reparto,
            nota_redaccion="muy rapido y simple")
        self.assertFalse(revision["valido"])
        self.assertTrue(any("hornear" in p for p in revision["problemas"]))

    def test_preferencia_proteina_carbos_evita_queso_con_sandia(self):
        canasta = {
            "dias": 7,
            "alimentos": [
                {"nombre": "Queso fresco", "gramos": 546.4},
                {"nombre": "Azucar comercial", "gramos": 108.2},
                {"nombre": "Palta fuerte", "gramos": 1216.4},
                {"nombre": "Pechuga de pavo", "gramos": 2020.4},
                {"nombre": "Fideos tallarin", "gramos": 1500.0},
                {"nombre": "Lechuga", "gramos": 50.0},
                {"nombre": "Tomate", "gramos": 213.1},
                {"nombre": "Sandia", "gramos": 1000.0},
                {"nombre": "Lenteja", "gramos": 770.1},
                {"nombre": "Papa blanca", "gramos": 3069.8},
                {"nombre": "Zanahoria", "gramos": 286.9},
            ],
        }
        nota = (
            "quiero algo breve de hacer, muy rapido y con la menor cantidad "
            "de herramientas de cocina. proteinas con carbohidratos "
            "saciantes y rapidos, evitar queso con sandia"
        )
        reparto = repartir_comidas(canasta, nota_redaccion=nota)
        por_nombre = {c["nombre"]: set(c["ingredientes"]) for c in reparto}
        for ingredientes in por_nombre.values():
            self.assertFalse(
                {"Queso fresco", "Sandia"} <= ingredientes,
                "queso y sandia no deben ir en la misma comida")
        self.assertIn("Papa blanca", por_nombre["Desayuno"])
        self.assertIn("Queso fresco", por_nombre["Desayuno"])
        self.assertIn("Pechuga de pavo", por_nombre["Almuerzo"])
        self.assertIn("Fideos tallarin", por_nombre["Almuerzo"])
        self.assertIn("Sandia", por_nombre["Almuerzo"])
        menu = menu_determinista(canasta, reparto, nota_redaccion=nota)
        nombres = " ".join(
            comida["nombre"].lower()
            for comida in menu["dias"][0]["comidas"])
        self.assertNotIn("queso con sandia", nombres)
        self.assertIn("de postre", nombres)
        revision = validar_menu(
            menu, canasta, [], reparto=reparto, nota_redaccion=nota)
        self.assertTrue(revision["valido"], revision["problemas"])

    def test_preferencia_ligera_cambia_presentacion_del_respaldo(self):
        self.assertTrue(
            es_preferencia_ligera("mezclar proteina con carbos ligeros"))
        self.assertTrue(es_preferencia_ligera(
            "acompanamientos de bajo aporte calorico"))
        reparto = repartir_comidas(CANASTA)
        normal = menu_determinista(CANASTA, reparto)
        ligero = menu_determinista(
            CANASTA, reparto,
            nota_redaccion="mezclar la proteina con carbos ligeros")
        nombres_normales = [
            comida["nombre"] for comida in normal["dias"][0]["comidas"]]
        nombres_ligeros = [
            comida["nombre"] for comida in ligero["dias"][0]["comidas"]]
        self.assertNotEqual(nombres_normales, nombres_ligeros)
        self.assertTrue(any(
            nombre.lower().startswith(("pechuga", "pavo", "pollo",
                                       "lentejas", "frejoles"))
            for nombre in nombres_ligeros))
        revision = validar_menu(
            ligero, CANASTA, [], reparto=reparto,
            nota_redaccion="mezclar la proteina con carbos ligeros")
        self.assertTrue(revision["valido"], revision["problemas"])

    def test_mismo_plato_desayuno_y_almuerzo_repite_nombre_pasos_y_suma(self):
        self.assertTrue(es_preferencia_mismo_desayuno_almuerzo(
            "usar mismo plato en desayuno y almuerzo, una sola coccion"))
        self.assertTrue(es_preferencia_mismo_desayuno_almuerzo(
            "no me molesta comer lo mismo desayuno y almuerzo"))
        self.assertFalse(es_preferencia_mismo_desayuno_almuerzo(
            "comidas rapidas"))
        canasta = {
            "dias": 7,
            "alimentos": [
                {"nombre": "Avena", "gramos": 2588.0},
                {"nombre": "Huevos", "gramos": 2500.0},
                {"nombre": "Pechuga de pollo", "gramos": 617.0},
                {"nombre": "Camote", "gramos": 3349.0},
                {"nombre": "Sandia", "gramos": 1000.0},
                {"nombre": "Azucar comercial", "gramos": 100.0},
                {"nombre": "Lechuga", "gramos": 2074.0},
                {"nombre": "Brocoli", "gramos": 2000.0},
                {"nombre": "Acelga", "gramos": 150.0},
            ],
        }
        nota = (
            "quiero algo breve de hacer, muy rapido y con la menor cantidad "
            "de herramientas de cocina. proteinas con carbohidratos "
            "saciantes y rapidos; evitar queso con sandia. usar mismo plato "
            "en desayuno y almuerzo, preparacion rapida, una sola coccion"
        )
        reparto = repartir_comidas(canasta, nota_redaccion=nota)
        desayuno, almuerzo = reparto[0], reparto[1]
        self.assertEqual(set(desayuno["ingredientes"]),
                         set(almuerzo["ingredientes"]))
        for nombre in desayuno["ingredientes"]:
            diario = round(
                next(a["gramos"] for a in canasta["alimentos"]
                     if a["nombre"] == nombre) / 7, 1)
            self.assertAlmostEqual(
                desayuno["ingredientes"][nombre]
                + almuerzo["ingredientes"][nombre],
                diario, places=1)
        menu = menu_determinista(canasta, reparto, nota_redaccion=nota)
        comidas = menu["dias"][0]["comidas"]
        self.assertEqual(comidas[0]["nombre"], comidas[1]["nombre"])
        self.assertEqual(comidas[0]["pasos"], comidas[1]["pasos"])
        self.assertIn("pechuga", comidas[0]["nombre"].lower())
        revision = validar_menu(
            menu, canasta, [], reparto=reparto, nota_redaccion=nota)
        self.assertTrue(revision["valido"], revision["problemas"])
        comidas[1]["nombre"] = "Otro plato distinto"
        revision = validar_menu(
            menu, canasta, [], reparto=reparto, nota_redaccion=nota)
        self.assertFalse(revision["valido"])
        self.assertTrue(any("mismo plato" in p
                            for p in revision["problemas"]))

    def test_preferencia_rapida_limita_pasos_en_respaldo(self):
        self.assertTrue(es_preferencia_rapida("comidas muy rapidas"))
        self.assertTrue(es_preferencia_rapida("lo mas simple posible"))
        self.assertFalse(es_preferencia_rapida("sin picante"))
        reparto = repartir_comidas(CANASTA)
        menu = menu_determinista(
            CANASTA, reparto, nota_redaccion="muy rapido y simple")
        for comida in menu["dias"][0]["comidas"]:
            self.assertLessEqual(len(comida["pasos"]), 3)
            self.assertIn("en crudo", comida["pasos"][0].lower())
        revision = validar_menu(menu, CANASTA, [], reparto=reparto)
        self.assertTrue(revision["valido"], revision["problemas"])


if __name__ == "__main__":
    unittest.main()
