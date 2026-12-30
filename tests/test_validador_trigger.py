import unittest

from src.validador_trigger import validar

BASE = {
    "persona": {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
                "estatura_cm": 170.0, "actividad": "moderado"},
    "objetivo": {"tipo": "min_costo"},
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

    def test_campos_eliminados_y_presupuesto_se_ignoran(self):
        persona = {**BASE["persona"], "embarazo": True,
                   "lactancia": True, "condiciones_medicas": ["renal"]}
        resultado = validar(base_con(persona=persona,
                                     presupuesto_semanal="no-aplica"))
        self.assertEqual(resultado["estado"], "valido")
        self.assertNotIn("embarazo", resultado["persona"])
        self.assertNotIn("condiciones_medicas", resultado["persona"])
        self.assertNotIn("presupuesto", resultado)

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

    def test_max_proteina_sin_presupuesto_es_valido(self):
        datos = base_con(objetivo={"tipo": "max_proteina"})
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertAlmostEqual(resultado["metas"]["proteina"]["valor_dia"],
                               140.0, places=1)

    def test_objetivos_multiples_combinan_metas(self):
        datos = base_con(
            objetivo={"tipo": "min_costo",
                      "tipos": ["min_costo", "max_proteina",
                                "min_calorias"]})
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertEqual(resultado["objetivos"],
                         ["min_costo", "max_proteina", "min_calorias"])
        self.assertAlmostEqual(resultado["metas"]["proteina"]["valor_dia"],
                               140.0, places=1)
        self.assertAlmostEqual(
            resultado["metas"]["kcal"]["valor_dia"],
            resultado["requerimientos"]["kcal"] * 0.9, places=1)

    def test_deficit_calorias_no_aplica_a_menores(self):
        datos = base_con(
            persona={"edad": 15, "sexo": "varon", "peso_kg": 55.0,
                     "estatura_cm": 165.0, "actividad": "ligero"},
            objetivo={"tipo": "min_calorias"})
        self.assertEqual(validar(datos)["estado"], "invalido")

    def test_max_hierro_con_meta_limitada_al_techo(self):
        datos = base_con(
            objetivo={"tipo": "max_hierro"},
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

    def test_alias_comunes_de_sexo_y_actividad_se_normalizan(self):
        datos = base_con(persona={
            "edad": 34, "sexo": "hombre", "peso_kg": 74.8,
            "estatura_cm": 173.0, "actividad": "moderada"})
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertEqual(resultado["persona"]["sexo"], "varon")
        self.assertEqual(resultado["persona"]["actividad"], "moderado")
        invalido = base_con(persona={
            "edad": 34, "sexo": "otro", "peso_kg": 74.8,
            "estatura_cm": 173.0, "actividad": "moderada"})
        self.assertEqual(validar(invalido)["estado"], "invalido")

    def test_metas_alergias_y_exclusiones_nulas_se_aceptan(self):
        datos = base_con(
            objetivo={"tipo": "min_costo",
                      "tipos": ["min_costo", "max_proteina"]},
            metas=None, alergias=None, exclusiones=None)
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        self.assertEqual(resultado["alergias"], [])
        self.assertAlmostEqual(resultado["metas"]["proteina"]["valor_dia"],
                               140.0, places=1)

    def test_presupuesto_no_numerico_se_ignora(self):
        datos = base_con(objetivo={"tipo": "max_proteina"},
                         presupuesto_semanal="abc")
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")

    def test_meta_no_dict_rechaza(self):
        datos = base_con(metas=["proteina"])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "invalido")

    def test_alergias_como_texto_rechaza(self):
        resultado = validar(base_con(alergias="mani"))
        self.assertEqual(resultado["estado"], "invalido")

    def test_exclusiones_como_texto_rechaza(self):
        resultado = validar(base_con(exclusiones="cerdo"))
        self.assertEqual(resultado["estado"], "invalido")

    def test_proteina_con_techo_bajo_se_eleva_al_basal(self):
        datos = base_con(metas=[{"nutriente": "proteina", "operador": "<=",
                                 "valor": 0.5, "base": "g_por_kg_peso"}])
        resultado = validar(datos)
        self.assertAlmostEqual(resultado["metas"]["proteina"]["valor_dia"],
                               56.0, places=1)
        self.assertTrue(resultado["clamps"])

    def test_deficit_kcal_se_limita(self):
        datos = base_con(metas=[{"nutriente": "kcal", "operador": "<=",
                                 "valor": 500.0}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        piso = resultado["requerimientos"]["kcal"] * 0.85
        self.assertAlmostEqual(resultado["metas"]["kcal"]["valor_dia"],
                               piso, places=1)

    def test_objetivos_sin_meta_derivan_meta_segura(self):
        casos = {
            "max_proteina": ("proteina", ">="),
            "max_hierro": ("hierro", ">="),
            "min_carbohidrato": ("carbohidrato", "<="),
            "min_grasa": ("grasa", "<="),
            "min_calorias": ("kcal", "<="),
        }
        for objetivo, (nutriente, operador) in casos.items():
            with self.subTest(objetivo=objetivo):
                resultado = validar(base_con(objetivo={"tipo": objetivo}))
                self.assertEqual(resultado["estado"], "valido")
                meta = resultado["metas"][nutriente]
                self.assertEqual(meta["operador"], operador)
                if objetivo == "max_proteina":
                    esperado = 140.0
                elif objetivo == "min_calorias":
                    esperado = resultado["requerimientos"]["kcal"] * 0.9
                else:
                    esperado = resultado["requerimientos"][nutriente]
                self.assertAlmostEqual(meta["valor_dia"], esperado, places=1)

    def test_max_proteina_sugerida_2g_por_kg_se_deriva(self):
        resultado = validar(base_con(
            objetivo={"tipo": "max_proteina"},
            metas=[{"nutriente": "proteina", "operador": ">=",
                    "valor": 2.0, "base": "g_por_kg_peso"}]))
        self.assertEqual(resultado["estado"], "valido")
        self.assertAlmostEqual(
            resultado["metas"]["proteina"]["valor_dia"], 140.0, places=1)

    def test_persona_rechaza_booleanos_y_edad_decimal(self):
        booleano = base_con(persona={
            "edad": True, "sexo": "varon", "peso_kg": 70.0,
            "estatura_cm": 170.0, "actividad": "moderado"})
        self.assertEqual(validar(booleano)["estado"], "invalido")
        decimal = base_con(persona={
            "edad": 1.9, "sexo": "varon", "peso_kg": 70.0,
            "estatura_cm": 170.0, "actividad": "moderado"})
        self.assertEqual(validar(decimal)["estado"], "invalido")
        campo_viejo = base_con(persona={
            "edad": 30, "sexo": "varon", "peso_kg": 70.0,
            "estatura_cm": 170.0, "actividad": "moderado",
            "embarazo": "si"})
        self.assertEqual(validar(campo_viejo)["estado"], "valido")

    def test_dias_decimal_rechaza(self):
        resultado = validar(base_con(dias=3.9))
        self.assertEqual(resultado["estado"], "invalido")
        resultado_texto = validar(base_con(dias="3.5"))
        self.assertEqual(resultado_texto["estado"], "invalido")

    def test_rechaza_no_finitos_y_objetivo_no_hashable(self):
        from math import inf, nan
        meta_nan = base_con(metas=[{
            "nutriente": "proteina", "operador": ">=", "valor": nan}])
        self.assertEqual(validar(meta_nan)["estado"], "invalido")
        meta_inf = base_con(metas=[{
            "nutriente": "proteina", "operador": ">=", "valor": inf}])
        self.assertEqual(validar(meta_inf)["estado"], "invalido")
        presupuesto_inf = base_con(
            objetivo={"tipo": "max_proteina"}, presupuesto_semanal=inf)
        self.assertEqual(validar(presupuesto_inf)["estado"], "valido")
        presupuesto_nan = base_con(
            objetivo={"tipo": "max_proteina"}, presupuesto_semanal=nan)
        self.assertEqual(validar(presupuesto_nan)["estado"], "valido")
        objetivo_lista = base_con(objetivo={"tipo": ["min_costo"]})
        self.assertEqual(validar(objetivo_lista)["estado"], "invalido")

    def test_booleanos_en_metas_y_dias_rechazan(self):
        meta_bool = base_con(metas=[{
            "nutriente": "proteina", "operador": ">=", "valor": True}])
        self.assertEqual(validar(meta_bool)["estado"], "invalido")
        dias_bool = base_con(dias=True)
        self.assertEqual(validar(dias_bool)["estado"], "invalido")

    def test_objetivo_no_dict_rechaza(self):
        resultado = validar(base_con(objetivo="min_costo"))
        self.assertEqual(resultado["estado"], "invalido")
        self.assertIn("objetivo invalido", resultado["motivo"])

    def test_elemento_de_meta_no_objeto_rechaza(self):
        resultado = validar(base_con(metas=["proteina"]))
        self.assertEqual(resultado["estado"], "invalido")
        self.assertIn("objeto", resultado["motivo"])

    def test_alergias_y_exclusiones_no_lista_rechazan(self):
        for campo in ("alergias", "exclusiones"):
            with self.subTest(campo=campo):
                resultado = validar(base_con(**{campo: "mani"}))
                self.assertEqual(resultado["estado"], "invalido")
                self.assertIn("lista", resultado["motivo"])

    def test_proteina_techo_bajo_se_eleva_al_basal_directo(self):
        from src.requerimientos import cargar_configuracion
        from src.validador_trigger import clamps_de_meta

        persona = {"peso_kg": 70.0}
        requerimientos = {"kcal": 2500.0, "proteina": 56.0}
        meta, clamps = clamps_de_meta(
            "proteina", "<=", 30.0, persona, requerimientos,
            cargar_configuracion())
        self.assertAlmostEqual(meta["valor_dia"], 56.0)
        self.assertTrue(clamps)
        meta_alta, clamps_alta = clamps_de_meta(
            "proteina", "<=", 300.0, persona, requerimientos,
            cargar_configuracion())
        self.assertAlmostEqual(meta_alta["valor_dia"], 154.0, places=1)
        self.assertTrue(clamps_alta)


    def test_meta_duplicada_rechaza(self):
        datos = base_con(metas=[
            {"nutriente": "proteina", "operador": ">=", "valor": 60.0},
            {"nutriente": "proteina", "operador": "<=", "valor": 120.0},
        ])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "invalido")
        self.assertIn("duplicada", resultado["motivo"])

    def test_grasa_sobre_techo_se_limita_al_35_por_ciento(self):
        datos = base_con(metas=[{"nutriente": "grasa", "operador": ">=",
                                 "valor": 500.0}])
        resultado = validar(datos)
        self.assertEqual(resultado["estado"], "valido")
        techo = 0.35 * resultado["requerimientos"]["kcal"] / 9.0
        self.assertAlmostEqual(resultado["metas"]["grasa"]["valor_dia"],
                               techo, places=1)
        self.assertTrue(resultado["clamps"])

    def test_altura_exacta_y_meta_proteina_por_peso(self):
        persona = {"edad": 30, "sexo": "varon", "peso_kg": 65.0,
                   "estatura_cm": 161.0, "actividad": "moderado"}
        resultado = validar({
            "persona": persona,
            "objetivo": {"tipo": "max_proteina",
                         "tipos": ["max_proteina"]},
        })
        self.assertEqual(resultado["estado"], "valido")
        self.assertEqual(resultado["persona"]["estatura_cm"], 161.0)
        self.assertEqual(resultado["requerimientos"]["proteina"], 52.0)
        self.assertEqual(resultado["metas"]["proteina"]["valor_dia"], 130.0)

    def test_lactancia_y_condicion_ignoradas(self):
        persona = {**BASE["persona"], "lactancia": True,
                   "condiciones_medicas": ["renal"]}
        resultado = validar(base_con(persona=persona))
        self.assertEqual(resultado["estado"], "valido")


if __name__ == "__main__":
    unittest.main()
