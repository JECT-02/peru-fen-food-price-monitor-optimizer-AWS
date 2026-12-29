import unittest

from src.solver import NUTRIENTES, resolver, resolver_alternativas

GRUPOS_PROTEINA = ("Carnes y pescados", "Lacteos y huevos", "Legumbres")
GRUPOS_VERDURA = ("Hortalizas",)

ALIMENTOS = [
    {"id": 1, "nombre": "Arroz grano blanco fortificado", "grupo": "Cereales y derivados",
     "precio_por_gramo": 0.004, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 3500,
     "nutrientes": {"kcal": 365, "proteina": 7.3, "grasa": 0.9, "carbohidrato": 80,
                    "hierro": 3.6, "calcio": 15, "vitamina_a": 0, "vitamina_c": 0}},
    {"id": 2, "nombre": "Fideos tallarin", "grupo": "Cereales y derivados",
     "precio_por_gramo": 0.006, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 2500,
     "nutrientes": {"kcal": 371, "proteina": 12, "grasa": 1.5, "carbohidrato": 74,
                    "hierro": 1.3, "calcio": 20, "vitamina_a": 0, "vitamina_c": 0}},
    {"id": 3, "nombre": "Pollo entero", "grupo": "Carnes y pescados",
     "precio_por_gramo": 0.012, "desperdicio": 0.0, "m_gramos": 200, "M_gramos": 3000,
     "nutrientes": {"kcal": 195, "proteina": 29, "grasa": 8.5, "carbohidrato": 0,
                    "hierro": 0.9, "calcio": 14, "vitamina_a": 25, "vitamina_c": 0}},
    {"id": 4, "nombre": "Huevos", "grupo": "Lacteos y huevos",
     "precio_por_gramo": 0.010, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 1500,
     "nutrientes": {"kcal": 155, "proteina": 12.6, "grasa": 10.5, "carbohidrato": 1,
                    "hierro": 1.3, "calcio": 55, "vitamina_a": 95, "vitamina_c": 0}},
    {"id": 5, "nombre": "Lentejas", "grupo": "Legumbres",
     "precio_por_gramo": 0.008, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 1500,
     "nutrientes": {"kcal": 338, "proteina": 25, "grasa": 1.1, "carbohidrato": 60,
                    "hierro": 7.5, "calcio": 56, "vitamina_a": 0, "vitamina_c": 0}},
    {"id": 6, "nombre": "Zanahoria", "grupo": "Hortalizas",
     "precio_por_gramo": 0.005, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 2500,
     "nutrientes": {"kcal": 41, "proteina": 0.9, "grasa": 0.2, "carbohidrato": 9.6,
                    "hierro": 0.5, "calcio": 40, "vitamina_a": 830, "vitamina_c": 6}},
    {"id": 7, "nombre": "Espinaca", "grupo": "Hortalizas",
     "precio_por_gramo": 0.006, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 1500,
     "nutrientes": {"kcal": 23, "proteina": 2.9, "grasa": 0.4, "carbohidrato": 3.6,
                    "hierro": 2.7, "calcio": 99, "vitamina_a": 469, "vitamina_c": 28}},
    {"id": 8, "nombre": "Tomate", "grupo": "Hortalizas",
     "precio_por_gramo": 0.006, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 2000,
     "nutrientes": {"kcal": 18, "proteina": 0.9, "grasa": 0.2, "carbohidrato": 3.9,
                    "hierro": 0.3, "calcio": 10, "vitamina_a": 42, "vitamina_c": 14}},
    {"id": 10, "nombre": "Leche evaporada", "grupo": "Lacteos y huevos",
     "precio_por_gramo": 0.007, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 3000,
     "nutrientes": {"kcal": 130, "proteina": 7.5, "grasa": 5.5, "carbohidrato": 10.5,
                    "hierro": 0.2, "calcio": 280, "vitamina_a": 60, "vitamina_c": 1}},
    {"id": 11, "nombre": "Naranja", "grupo": "Frutas",
     "precio_por_gramo": 0.004, "desperdicio": 0.0, "m_gramos": 100, "M_gramos": 2500,
     "nutrientes": {"kcal": 47, "proteina": 0.9, "grasa": 0.1, "carbohidrato": 12,
                    "hierro": 0.2, "calcio": 40, "vitamina_a": 39, "vitamina_c": 53}},
    {"id": 9, "nombre": "Aceite vegetal", "grupo": "Aceites y otros",
     "precio_por_gramo": 0.010, "desperdicio": 0.0, "m_gramos": 50, "M_gramos": 700,
     "nutrientes": {"kcal": 884, "proteina": 0, "grasa": 100, "carbohidrato": 0,
                    "hierro": 0, "calcio": 0, "vitamina_a": 0, "vitamina_c": 0}},
]

REQUERIMIENTOS_ADULTO = {
    "kcal": 14000, "proteina": 350, "grasa": 490, "carbohidrato": 2044,
    "hierro": 84, "calcio": 7000, "vitamina_a": 4200, "vitamina_c": 630,
}


class PruebasSolver(unittest.TestCase):
    def resolver_adulto(self, **kwargs):
        return resolver(ALIMENTOS, REQUERIMIENTOS_ADULTO, "balanceado",
                        margen_abarrote=5.0,
                        grupos_proteina=GRUPOS_PROTEINA,
                        grupos_verdura=GRUPOS_VERDURA, **kwargs)

    def test_adulto_2000_kcal_cubre_tolerancias(self):
        solucion = self.resolver_adulto()
        self.assertEqual(solucion["estado"], "optimo")
        for nutriente in NUTRIENTES:
            requerido = REQUERIMIENTOS_ADULTO[nutriente]
            self.assertGreaterEqual(solucion["nutrientes"][nutriente],
                                    0.9 * requerido - 1e-6, nutriente)
            self.assertLessEqual(solucion["nutrientes"][nutriente],
                                 1.1 * requerido + 1e-6, nutriente)
        self.assertEqual(solucion["costo_total"],
                         round(solucion["costo_alimentos"] + 5.0, 2))

    def test_limites_porcion_respetados(self):
        solucion = self.resolver_adulto()
        limites = {a["id"]: (a["m_gramos"], a["M_gramos"]) for a in ALIMENTOS}
        for alimento in solucion["alimentos"]:
            minimo, maximo = limites[alimento["id"]]
            self.assertGreaterEqual(alimento["gramos"], minimo)
            self.assertLessEqual(alimento["gramos"], maximo)

    def test_kcal_aporte_suma_al_total(self):
        solucion = self.resolver_adulto()
        desglose = round(sum(a["kcal_aporte"] for a in solucion["alimentos"]),
                         1)
        self.assertAlmostEqual(desglose, solucion["nutrientes"]["kcal"],
                               delta=0.5)
        mayor = max(solucion["alimentos"], key=lambda a: a["kcal_aporte"])
        self.assertEqual(mayor["nombre"], "Arroz grano blanco fortificado")

    def test_hogar_de_4(self):
        requerimientos = {n: v * 3.2 for n, v in REQUERIMIENTOS_ADULTO.items()}
        solucion = resolver(ALIMENTOS, requerimientos, "balanceado",
                            margen_abarrote=5.0,
                            grupos_proteina=GRUPOS_PROTEINA,
                            grupos_verdura=GRUPOS_VERDURA, escala_hogar=3.2)
        self.assertEqual(solucion["estado"], "optimo")
        for nutriente in NUTRIENTES:
            requerido = requerimientos[nutriente]
            self.assertGreaterEqual(solucion["nutrientes"][nutriente],
                                    0.9 * requerido - 1e-6, nutriente)

    def test_alergias_excluidas(self):
        solucion = self.resolver_adulto(alergias=(3, 4))
        ids = {a["id"] for a in solucion["alimentos"]}
        self.assertNotIn(3, ids)
        self.assertNotIn(4, ids)
        self.assertEqual(solucion["estado"], "optimo")

    def test_presupuesto_infactible_reporta_minimo_viable(self):
        solucion = self.resolver_adulto(presupuesto=5.0)
        self.assertEqual(solucion["estado"], "optimo_sin_presupuesto")
        self.assertGreater(len(solucion["alimentos"]), 0)
        self.assertGreater(solucion["costo_alimentos"], 5.0)

    def test_presupuesto_factible_respeta_tope(self):
        solucion = self.resolver_adulto(presupuesto=100.0)
        self.assertEqual(solucion["estado"], "optimo")
        self.assertLessEqual(solucion["costo_alimentos"], 100.0)

    def test_corte_de_variedad_reemplazado_por_mga(self):
        inicial = self.resolver_adulto()
        seleccion = [a["id"] for a in inicial["alimentos"]]
        alternativas = resolver_alternativas(
            ALIMENTOS, REQUERIMIENTOS_ADULTO, "balanceado",
            margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=2, delta=0.10)
        nueva = [a["id"] for a in alternativas[1]["alimentos"]]
        self.assertNotEqual(tuple(nueva), tuple(seleccion))

    def test_piso_micronutrientes_infactible_relaja_a_cobertura_minima(self):
        requerimientos = dict(REQUERIMIENTOS_ADULTO)
        requerimientos["vitamina_c"] = 5000.0
        bandas = {
            nutriente: (
                0.9 * requerimientos[nutriente],
                1.1 * requerimientos[nutriente],
            )
            for nutriente in ("hierro", "calcio", "vitamina_a", "vitamina_c")
        }
        soluciones = resolver_alternativas(
            ALIMENTOS, requerimientos, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA,
            grupos_verdura=GRUPOS_VERDURA, K=2, delta=0.10,
            bandas_seguras=bandas)
        for solucion in soluciones:
            self.assertTrue(str(solucion["estado"]).startswith(
                ("optimo", "alternativa_")))
            self.assertIn("cobertura_micronutrientes", solucion)
            self.assertIn("nutrientes_relajados", solucion)
        self.assertIn(
            "vitamina_c", soluciones[0]["nutrientes_relajados"])
        self.assertLess(
            soluciones[0]["cobertura_micronutrientes"]["vitamina_c"], 0.9)

    def test_determinismo(self):
        primera = self.resolver_adulto()
        segunda = self.resolver_adulto()
        self.assertEqual(primera, segunda)


if __name__ == "__main__":
    unittest.main()
