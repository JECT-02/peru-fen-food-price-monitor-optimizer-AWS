import unittest

from src.validador_trigger import MENSAJE_FUERA_DE_ALCANCE, validar

BASE = {
    "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                "estatura_cm": 170.0, "actividad": "moderado"},
    "objetivo": {"tipo": "min_costo"},
    "presupuesto_semanal": 200.0,
}


def base_con(**cambios) -> dict:
    datos = {**BASE, **cambios}
    return datos


class PruebasValidadorTrigger(unittest.TestCase):
    def test_trigger_valido_sin_metas(self):
        resultado = validar(base_con())
        self.assertEqual(resultado["estado"], "valido")
        self.assertEqual(resultado["objetivo"], "min_costo")
        self.assertEqual(resultado["dias"], 7)
        self.assertAlmostEqual(resultado["requerimientos"]["kcal"],
                               2507.1, places=1)
        self.assertEqual(resultado["alergias"], [])

    def test_meta_proteina_por_kg_se_deriva_al_peso(self):
        datos = base_con(metas=[{"nutriente": "proteina", "operador": ">=",
                                 "valor": 2.2, "base": "g_por_kg_peso"}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertAlmostEqual(resultado["metas"]["proteina"]["valor_dia"],
                               154.0, places=1)
        self.assertEqual(resultado["clamps"], [])

    def test_proteina_sobre_techo_se_limita(self):
        datos = base_con(metas=[{"nutriente": "proteina", "operador": ">=",
                                 "valor": 3.0, "base": "g_por_kg_peso"}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertAlmostEqual(resultado["metas"]["proteina"]["valor_dia"],
                               154.0, places=1)
        self.assertTrue(resultado["clamps"])

    def test_proteina_bajo_basal_se_eleva(self):
        datos = base_con(metas=[{"nutriente": "proteina", "operador": ">=",
                                 "valor": 0.5, "base": "g_por_kg_peso"}])
        resultado = validar(datos)
        self.assertAlmostEqual(resultado["metas"]["proteina"]["valor_dia"],
                               56.0, places=1)

    def test_embarazo_declina(self):
        persona = {**BASE["persona"], "embarazo": True}
        resultado = validar(base_con(persona=persona))
        self.assertEqual(resultado["estado"], "declinado")
        self.assertEqual(resultado["motivo"], MENSAJE_FUERA_DE_ALCANCE)

    def test_condicion_medica_declina(self):
        persona = {**BASE["persona"], "condiciones_medicas": ["renal"]}
        resultado = validar(base_con(persona=persona))
        self.assertEqual(resultado["estado"], "declinado")

    def test_sexo_invalido_rechaza(self):
        persona = {**BASE["persona"], "sexo": "otro"}
        resultado = validar(base_con(persona=persona))
        self.assertEqual(resultado["estado"], "invalido")

    def test_peso_implausible_rechaza(self):
        persona = {**BASE["persona"], "peso_kg": 400.0}
        resultado = validar(base_con(persona=persona))
        self.assertEqual(resultado["estado"], "invalido")

    def test_objetivo_fuera_de_lista_rechaza(self):
        datos = base_con(objetivo={"tipo": "max_ganancias"})
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "invalido")

    def test_max_sin_presupuesto_rechaza(self):
        datos = base_con(objetivo={"tipo": "max_proteina"},
                         presupuesto_semanal=None)
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "invalido")

    def test_max_hierro_con_meta_limitada_al_techo(self):
        datos = base_con(
            objetivo={"tipo": "max_hierro"},
            presupuesto_semanal=250.0,
            metas=[{"nutriente": "hierro", "operador": ">=", "valor": 60.0}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertAlmostEqual(resultado["metas"]["hierro"]["valor_dia"],
                               45.0, places=1)

    def test_min_carbohidrato_con_piso_de_seguridad(self):
        datos = base_con(
            objetivo={"tipo": "min_carbohidrato"},
            metas=[{"nutriente": "carbohidrato", "operador": "<=",
                    "valor": 50.0}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertAlmostEqual(
            resultado["metas"]["carbohidrato"]["valor_dia"], 130.0, places=1)

    def test_operador_inconsistente_con_objetivo_rechaza(self):
        datos = base_con(
            objetivo={"tipo": "max_proteina"},
            presupuesto_semanal=250.0,
            metas=[{"nutriente": "proteina", "operador": "<=",
                    "valor": 150.0}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "invalido")

    def test_base_g_por_kg_solo_proteina(self):
        datos = base_con(metas=[{"nutriente": "hierro", "operador": ">=",
                                 "valor": 1.0, "base": "g_por_kg_peso"}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "invalido")

    def test_metas_ajenas_al_objetivo_rechazan(self):
        datos = base_con(
            objetivo={"tipo": "max_proteina"},
            presupuesto_semanal=250.0,
            metas=[{"nutriente": "calcio", "operador": ">=", "valor": 1000.0}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "invalido")

    def test_dias_fuera_de_rango_rechaza(self):
        resultado = validar(base_con(dias=30))
        self.assertEqual(resultado["estado"], "invalido")

    def test_alergias_se_normalizan_y_ordenan(self):
        resultado = validar(base_con(alergias=["huevo", "pollo", " huevo "]))
        self.assertEqual(resultado["alergias"], ["huevo", "pollo"])

    def test_sin_objetivo_usa_min_costo(self):
        datos = {k: v for k, v in BASE.items() if k != "objetivo"}
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertEqual(resultado["objetivo"], "min_costo")

    def test_deficit_kcal_se_limita(self):
        datos = base_con(metas=[{"nutriente": "kcal", "operador": "<=",
                                 "valor": 500.0}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        piso = resultado["requerimientos"]["kcal"] * 0.8
        self.assertAlmostEqual(resultado["metas"]["kcal"]["valor_dia"],
                               piso, places=1)


if __name__ == "__main__":
    unittest.main()
