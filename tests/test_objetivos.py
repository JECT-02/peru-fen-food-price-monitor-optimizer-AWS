import unittest

from src.solver import (OBJETIVOS_MAX, OBJETIVOS_MIN,
                        resolver, resolver_alternativas)
from tests.test_solver import (
    ALIMENTOS,
    GRUPOS_PROTEINA,
    GRUPOS_VERDURA,
    REQUERIMIENTOS_ADULTO,
)

REQUERIMIENTO = dict(REQUERIMIENTOS_ADULTO)
PISOS = {"carbohidrato": 910.0, "grasa": 311.1}
TECHOS = {"hierro": 315.0, "calcio": 17500.0,
          "vitamina_a": 21000.0, "vitamina_c": 14000.0}


class PruebasObjetivos(unittest.TestCase):
    def resolver_con(self, objetivo, metas=None, presupuesto=None, **kwargs):
        return resolver(
            ALIMENTOS, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            objetivo=objetivo, metas=metas, pisos_minimos=PISOS,
            techos=TECHOS, presupuesto=presupuesto, **kwargs)

    def test_min_costo_sigue_siendo_el_default(self):
        base = self.resolver_con("min_costo")
        default = self.resolver_con(None) if False else resolver(
            ALIMENTOS, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA)
        self.assertEqual(base["estado"], "optimo")
        self.assertEqual(default["costo_alimentos"], base["costo_alimentos"])

    def test_max_proteina_supera_al_min_costo(self):
        minimo = self.resolver_con("min_costo")
        maximo = self.resolver_con(
            "max_proteina", metas={"proteina": (">=", REQUERIMIENTO["proteina"])},
            presupuesto=300.0)
        self.assertEqual(maximo["estado"], "optimo")
        self.assertGreater(maximo["nutrientes"]["proteina"],
                           minimo["nutrientes"]["proteina"])
        self.assertLessEqual(maximo["costo_alimentos"], 300.0)

    def test_max_proteina_respeta_techo_de_seguridad_configurado(self):
        solucion = resolver(
            ALIMENTOS, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            objetivo="max_proteina",
            metas={"proteina": (">=", REQUERIMIENTO["proteina"])},
            pisos_minimos=PISOS,
            techos={**TECHOS, "proteina": 450.0},
            presupuesto=300.0)
        self.assertEqual(solucion["estado"], "optimo")
        self.assertAlmostEqual(solucion["nutrientes"]["proteina"], 450.0,
                               places=1)
        self.assertGreater(solucion["nutrientes"]["proteina"],
                           1.1 * REQUERIMIENTO["proteina"])

    def test_max_proteina_sin_presupuesto_se_rechaza(self):
        resultado = self.resolver_con(
            "max_proteina", metas={"proteina": (">=", REQUERIMIENTO["proteina"])})
        self.assertEqual(resultado["estado"], "objetivo_requiere_presupuesto")

    def test_meta_proteina_mueve_el_borde_de_banda(self):
        meta = REQUERIMIENTO["proteina"] * 1.2
        solucion = self.resolver_con(
            "min_costo", metas={"proteina": (">=", meta)})
        self.assertEqual(solucion["estado"], "optimo")
        self.assertGreaterEqual(solucion["nutrientes"]["proteina"],
                                meta - 1e-6)

    def test_min_carbohidrato_con_piso_de_seguridad(self):
        solucion = self.resolver_con(
            "min_carbohidrato",
            metas={"carbohidrato": ("<=", 1600.0)})
        self.assertEqual(solucion["estado"], "optimo")
        self.assertLessEqual(solucion["nutrientes"]["carbohidrato"], 1600.0)
        self.assertGreaterEqual(solucion["nutrientes"]["carbohidrato"],
                                PISOS["carbohidrato"] - 1e-6)

    def test_min_grasa_reduce_grasa_respetando_banda(self):
        minimo = self.resolver_con("min_costo")
        solucion = self.resolver_con(
            "min_grasa", metas={"grasa": ("<=", REQUERIMIENTO["grasa"])})
        self.assertEqual(solucion["estado"], "optimo")
        self.assertLessEqual(solucion["nutrientes"]["grasa"],
                             minimo["nutrientes"]["grasa"] + 1e-6)
        self.assertGreaterEqual(solucion["nutrientes"]["grasa"],
                                PISOS["grasa"] - 1e-6)

    def test_max_hierro_con_techo_de_seguridad(self):
        solucion = self.resolver_con(
            "max_hierro", metas={"hierro": (">=", REQUERIMIENTO["hierro"])},
            presupuesto=300.0)
        self.assertEqual(solucion["estado"], "optimo")
        self.assertLessEqual(solucion["nutrientes"]["hierro"],
                             TECHOS["hierro"] + 1e-6)
        self.assertGreater(solucion["nutrientes"]["hierro"],
                           REQUERIMIENTO["hierro"])

    def test_objetivo_fuera_de_lista_rechaza(self):
        resultado = self.resolver_con("max_ganancias")
        self.assertEqual(resultado["estado"], "objetivo_invalido")

    def test_objetivo_invalido_por_resolver_devuelve_estado(self):
        resultado = resolver(ALIMENTOS, REQUERIMIENTO, "balanceado",
                             objetivo="max_ganancias")
        self.assertEqual(resultado["estado"], "objetivo_invalido")

    def test_todos_los_objetivos_de_la_lista_blanca_resuelven(self):
        for objetivo in OBJETIVOS_MAX:
            solucion = self.resolver_con(
                objetivo,
                metas={OBJETIVOS_MAX[objetivo]:
                       (">=", REQUERIMIENTO[OBJETIVOS_MAX[objetivo]])},
                presupuesto=400.0)
            self.assertEqual(solucion["estado"], "optimo", objetivo)
        for objetivo in OBJETIVOS_MIN:
            solucion = self.resolver_con(
                objetivo,
                metas={OBJETIVOS_MIN[objetivo]:
                       ("<=", REQUERIMIENTO[OBJETIVOS_MIN[objetivo]])})
            self.assertEqual(solucion["estado"], "optimo", objetivo)


    def test_alternativas_mga_conservan_objetivo_distinto_de_min_costo(self):
        alternativas = resolver_alternativas(
            ALIMENTOS, REQUERIMIENTO, "balanceado", presupuesto=300.0,
            margen_abarrote=5.0, grupos_proteina=GRUPOS_PROTEINA,
            grupos_verdura=GRUPOS_VERDURA, objetivo="max_proteina",
            metas={"proteina": (">=", REQUERIMIENTO["proteina"])},
            pisos_minimos=PISOS, techos=TECHOS, K=2, delta=0.10)
        self.assertEqual(len(alternativas), 2)
        for alternativa in alternativas:
            self.assertEqual(alternativa["objetivo"], "max_proteina")

    def test_meta_por_techo_conserva_banda_inferior(self):
        techo = REQUERIMIENTO["proteina"] * 1.05
        solucion = self.resolver_con(
            "min_costo", metas={"proteina": ("<=", techo)})
        self.assertEqual(solucion["estado"], "optimo")
        self.assertGreaterEqual(solucion["nutrientes"]["proteina"],
                                0.9 * REQUERIMIENTO["proteina"] - 1e-6)
        self.assertLessEqual(solucion["nutrientes"]["proteina"], techo + 1e-6)

    def test_meta_kcal_por_techo_conserva_banda_inferior(self):
        techo = REQUERIMIENTO["kcal"] * 1.0
        solucion = self.resolver_con(
            "min_costo", metas={"kcal": ("<=", techo)})
        self.assertEqual(solucion["estado"], "optimo")
        self.assertGreaterEqual(solucion["nutrientes"]["kcal"],
                                0.9 * REQUERIMIENTO["kcal"] - 1e-6)
        self.assertLessEqual(solucion["nutrientes"]["kcal"], techo + 1e-6)


if __name__ == "__main__":
    unittest.main()
