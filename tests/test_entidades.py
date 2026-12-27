import unittest

from src.entidades import resolver_entidad


class PruebasEntidades(unittest.TestCase):
    def test_titulos_reales_resuelven_al_canonico(self):
        casos = {
            "Arroz Extra Costeno 5kg": "Arroz grano blanco",
            "Papa Amarilla La Feliz 5kg": "Papa amarilla",
            "Queso Fresco Maviri 400g": "Queso fresco",
            "Pollo Entero": "Pollo eviscerado",
            "Palta Fuerte": "Palta fuerte",
            "Naranja Valenciana": "Naranja",
            "Aji Amarillo Fresco": "Aji fresco",
            "Harina Bolivar 1kg": "Harina de trigo",
            "Fideo Cabello de Angel": "Fideos tallarin",
            "Papa Canchan 10kg": "Papa canchan",
            "Pescado Bonito": "Pescado bonito",
        }
        for titulo, esperado in casos.items():
            self.assertEqual(resolver_entidad(titulo), esperado, titulo)

    def test_presentaciones_fuera_de_canasta_no_resuelven(self):
        for titulo in ("Cebolla China",
                       "Zapallo Italiano", "Yogurt gloria",
                       "Atun en aceite Bella Austral", "Producto raro xyz",
                       ""):
            self.assertIsNone(resolver_entidad(titulo), titulo)

    def test_termino_especifico_gana_al_generico(self):
        self.assertEqual(resolver_entidad("Papa Huayro"),
                         "Papa huayro")


if __name__ == "__main__":
    unittest.main()
