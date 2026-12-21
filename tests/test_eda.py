import unittest

import pandas as pd

from src.eda import cercas_iqr, puntaje_z, variaciones_diarias, z_modificado


class PruebasDeteccion(unittest.TestCase):
    def test_z_modificado_con_serie_constante_es_none(self):
        serie = pd.Series([5.0] * 10)
        self.assertIsNone(z_modificado(5.0, serie))
        self.assertIsNone(puntaje_z(5.0, serie))

    def test_z_modificado_valor_central_es_cero(self):
        serie = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        self.assertEqual(z_modificado(3.0, serie), 0.0)

    def test_z_modificado_detecta_valor_extremo(self):
        serie = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 100.0])
        puntaje = z_modificado(100.0, serie)
        self.assertGreater(puntaje, 3.5)

    def test_cercas_iqr_excluyen_interquartil(self):
        serie = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        baja, alta = cercas_iqr(serie, k=1.5)
        self.assertLess(baja, 1.0)
        self.assertGreater(alta, 5.0)

    def test_variaciones_diarias(self):
        serie = pd.Series([10.0, 12.0, 6.0], index=["a", "b", "c"])
        variaciones = variaciones_diarias(serie)
        self.assertAlmostEqual(variaciones.iloc[0], 0.2)
        self.assertAlmostEqual(variaciones.iloc[1], -0.5)


if __name__ == "__main__":
    unittest.main()
