import unittest

from src.capacidades import (
    cargar_capacidades,
    operaciones_validas,
    texto_capacidades,
)
from src.solver import OBJETIVOS


class PruebasCapacidades(unittest.TestCase):
    def test_catalogo_cubre_los_objetivos_del_solver(self):
        catalogo = cargar_capacidades()
        self.assertTrue(catalogo.get("version"))
        self.assertEqual(set(catalogo["objetivos"]), set(OBJETIVOS))

    def test_operaciones_permitidas_son_las_esperadas(self):
        catalogo = cargar_capacidades()
        esperadas = {
            "elegir_objetivos", "agregar_objetivo", "quitar_objetivo",
            "excluir_alimento_o_grupo", "ajustar_dias",
            "expresar_preferencia_menu",
        }
        self.assertTrue(esperadas <= operaciones_validas(catalogo))

    def test_texto_capacidades_menciona_objetivos_y_preferencia(self):
        texto = texto_capacidades()
        self.assertIn("<capacidades_optimizador version=", texto)
        for objetivo in OBJETIVOS:
            self.assertIn(objetivo, texto)
        self.assertIn("expresar_preferencia_menu", texto)
        self.assertIn("carbohidratos ligeros", texto)
        catalogo = cargar_capacidades()
        self.assertIn(
            "no es un objetivo nutricional",
            catalogo["restricciones"]["preferencia_menu"])
        self.assertIn("siempre minimiza el costo", texto)
        for eliminado in ("presupuesto", "embarazo", "condiciones medicas"):
            self.assertNotIn(eliminado, texto.lower())


if __name__ == "__main__":
    unittest.main()
