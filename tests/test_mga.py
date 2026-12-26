import unittest

from src.solver import resolver_alternativas
from tests.test_solver import (
    ALIMENTOS,
    GRUPOS_PROTEINA,
    GRUPOS_VERDURA,
    REQUERIMIENTOS_ADULTO,
)

REQUERIMIENTO = dict(REQUERIMIENTOS_ADULTO)
DELTA = 0.10


def alternativas_base(**cambios):
    return resolver_alternativas(
        ALIMENTOS, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
        grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
        K=3, delta=DELTA, **cambios)


class PruebasMga(unittest.TestCase):
    def test_secuencia_determinista(self):
        primera = alternativas_base()
        segunda = alternativas_base()
        self.assertEqual(primera, segunda)

    def test_devuelve_K_alternativas_validas(self):
        alternativas = alternativas_base()
        self.assertEqual(len(alternativas), 3)
        self.assertEqual(alternativas[0]["estado"], "optimo")
        for indice, solucion in enumerate(alternativas[1:], start=1):
            self.assertEqual(solucion["estado"], f"alternativa_{indice}")

    def test_costo_dentro_del_slack(self):
        alternativas = alternativas_base()
        base = alternativas[0]["costo_alimentos"]
        tope = base * (1 + DELTA)
        for solucion in alternativas:
            self.assertLessEqual(solucion["costo_alimentos"],
                                 round(tope, 2) + 0.01)

    def test_optima_conserva_el_costo_minimo(self):
        alternativas = alternativas_base()
        costos = [a["costo_alimentos"] for a in alternativas]
        self.assertEqual(min(costos), costos[0])

    def test_alternativas_genuinamente_distintas(self):
        alternativas = alternativas_base()
        original = {a["id"]: a["gramos"]
                    for a in alternativas[0]["alimentos"]}
        for solucion in alternativas[1:]:
            otros = {a["id"]: a["gramos"] for a in solucion["alimentos"]}
            distintos = [i for i in original
                         if otros.get(i, 0.0) != original[i]]
            self.assertGreater(len(distintos), 0,
                               "alternativa identica a la optima")

    def test_bandas_nutricionales_en_todas_las_alternativas(self):
        alternativas = alternativas_base()
        for solucion in alternativas:
            for nutriente, requerido in REQUERIMIENTO.items():
                self.assertGreaterEqual(solucion["nutrientes"][nutriente],
                                        0.9 * requerido - 1e-6, nutriente)
                self.assertLessEqual(solucion["nutrientes"][nutriente],
                                     1.1 * requerido + 1e-6, nutriente)

    def test_sin_presupuesto_tambien_genera_alternativas(self):
        alternativas = resolver_alternativas(
            ALIMENTOS, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=2, delta=DELTA)
        self.assertEqual(len(alternativas), 2)

    def test_K_1_devuelve_solo_la_base(self):
        alternativas = resolver_alternativas(
            ALIMENTOS, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=1, delta=DELTA)
        self.assertEqual(len(alternativas), 1)
        self.assertEqual(alternativas[0]["estado"], "optimo")


if __name__ == "__main__":
    unittest.main()
