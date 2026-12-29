import unittest

from src.presentaciones import clasificar


class PruebasPresentaciones(unittest.TestCase):
    def test_saco_kilogramos(self):
        resultado = clasificar("Arroz Extra Añejo BELL'S Saco 10Kg", "")
        self.assertEqual(resultado["tipo"], "peso_fijo")
        self.assertEqual(resultado["peso"], 10.0)

    def test_granel_kilogramo(self):
        resultado = clasificar("Papa Blanca x kg", "")
        self.assertEqual(resultado["tipo"], "a_granel")
        self.assertEqual(resultado["peso"], 1.0)

    def test_paquete_multilata(self):
        resultado = clasificar(
            "Leche Evaporada Entera GLORIA Lata 390g", "Paquete 6un"
        )
        self.assertEqual(resultado["tipo"], "paquete")
        self.assertAlmostEqual(resultado["peso"], 2.34, places=3)

    def test_paquete_unidades(self):
        resultado = clasificar("Huevos Pardos Metro 30un", "")
        self.assertEqual(resultado["tipo"], "paquete_unidades")
        self.assertEqual(resultado["numero_unidades"], 30)

    def test_docena(self):
        resultado = clasificar("Huevos Rojos docena", "")
        self.assertEqual(resultado["tipo"], "docena")
        self.assertEqual(resultado["numero_unidades"], 12)

    def test_atado(self):
        resultado = clasificar("Beterraga en Atado x 4 und.", "")
        self.assertEqual(resultado["tipo"], "atado")
        self.assertAlmostEqual(resultado["peso"], 0.4, places=3)

    def test_bolsa_gramos(self):
        resultado = clasificar("Olluco Pack x 250g aprox.", "")
        self.assertEqual(resultado["tipo"], "peso_fijo")
        self.assertAlmostEqual(resultado["peso"], 0.25, places=3)

    def test_multiplicador_gramos(self):
        resultado = clasificar("Galleta Pack 2 x 500 g", "")
        self.assertAlmostEqual(resultado["peso"], 1.0, places=3)

    def test_multiplicador_litros(self):
        resultado = clasificar("Bebida 3 x 1 L", "")
        self.assertAlmostEqual(resultado["peso"], 3.0, places=3)
        self.assertEqual(resultado["unidad_peso"], "L")

    def test_litros(self):
        resultado = clasificar("Aceite Vegetal Metro 5L", "")
        self.assertEqual(resultado["tipo"], "peso_fijo")
        self.assertEqual(resultado["peso"], 5.0)
        self.assertEqual(resultado["unidad_peso"], "L")

    def test_militros(self):
        resultado = clasificar("Aceite de Ajonjolí Bércidda 270ml", "")
        self.assertAlmostEqual(resultado["peso"], 0.27, places=3)

    def test_unidades_pegadas(self):
        resultado = clasificar("Pan Francés Especial5un", "")
        self.assertEqual(resultado["tipo"], "paquete_unidades")
        self.assertEqual(resultado["numero_unidades"], 5)

    def test_indefinido(self):
        resultado = clasificar("Lechuga La Caserita", "")
        self.assertEqual(resultado["tipo"], "indefinido")

    def test_unidad_de_venta_kg_prevalece_sobre_titulo(self):
        resultado = clasificar("Pan Franc?s x und.", "", "kg")
        self.assertEqual(resultado["tipo"], "a_granel")
        self.assertEqual(resultado["peso"], 1.0)
        self.assertEqual(resultado["unidad_peso"], "kg")
        resultado = clasificar("Queso Fresco Gloria Bolsa 250g", "", "kg")
        self.assertEqual(resultado["peso"], 1.0)
        self.assertEqual(resultado["unidad_peso"], "kg")

    def test_prefijos_twopack_tripack_y_duopack(self):
        for texto, esperado in (
            ("Twopack Aceite Vegetal Primor 900ml", 1.8),
            ("Tripack Aceite Vegetal Primor Botella 900ml", 2.7),
            ("Avena SANTA CATALINA Duopack Bolsa 900g", 1.8),
            ("Twopack Fideo Tallar?n Nicolini 1kg", 2.0),
        ):
            with self.subTest(texto=texto):
                resultado = clasificar(texto, "")
                self.assertAlmostEqual(resultado["peso"], esperado, places=3)
                self.assertEqual(resultado["tipo"], "paquete")

    def test_paquete_por_unidades_multiplica_peso(self):
        for texto in ("Aceite vegetal 1 L x 6 un",
                      "Aceite vegetal 1 L x 6 unidades"):
            with self.subTest(texto=texto):
                resultado = clasificar(texto, "")
                self.assertEqual(resultado["tipo"], "paquete")
                self.assertAlmostEqual(resultado["peso"], 6.0, places=3)
                self.assertEqual(resultado["unidad_peso"], "L")
                self.assertEqual(resultado["numero_unidades"], 6)


if __name__ == "__main__":
    unittest.main()
