import unittest

from src.entidades import resolver_entidad


class PruebasEntidades(unittest.TestCase):
    def test_titulos_reales_resuelven_al_canonico(self):
        casos = {
            "Arroz Extra Costeno 5kg": "Arroz grano blanco",
            "Papa Amarilla La Feliz 5kg": "Papa amarilla",
            "Queso Fresco Maviri 400g": "Queso fresco",
            "Pollo Entero": "Pollo entero",
            "Pollo Entero con Menudencia Metro x kg": "Pollo entero",
            "Pollo Fresco Sin Menudencia Artisan x kg": "Pollo entero",
            "Pechuga de Pollo San Fernando": "Pechuga de pollo",
            "Suprema de Pollo": "Pechuga de pollo",
            "Pechuga de Pavo San Fernando": "Pechuga de pavo",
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

    def test_derivados_y_preparados_no_resuelven_como_insumo(self):
        for titulo in (
            "Vinagre de Arroz B?rcidda 500ml",
            "Caramelos Sin Az?car Werther's Original 70g",
            "Ensalada de Col con Ali?o 400g",
            "Hummus Cebolla Caramelizada Vocad Oh! 150g",
            "Harina de Arroz Coste?o 1 g",
            "Aceite de Girasol Spray Cuisine & Co 120g",
            "Aceite de palta NUA 30 ml",
            "Filete de Bonito en Aceite Vegetal Santorini 170g",
            "Chocolate Sin Az?car ORQUIDEA Bitter 80% Caja 90g",
            "Sopa Instant?nea con Fideos Shin Ramyun 68g",
            "Garbanzos Horneados Salados Gozana 90g",
            "Pasta de Palta Smash Vocad Oh! 150g",
            "Leche Entera UHT GLORIA Caja 946ml",
            "Arroz Mix Kiwicha y Linaza Huella Verde 500g",
            "Pollo Pollada San Fernando Bolsa 800 g / 2 Cuartos de Pollo",
            "Pierna de Pollo San Fernando",
            "Alitas de Pollo SADIA Bolsa 1kg",
            "Muslos de Pollo SADIA Bolsa 1kg",
            "Pollo Trozado con Menudencia Redondos 8 Piezas x kg",
            "Pollo a la Brasa Entero",
            "Pollo Rostizado Sin Papas",
            "Aderezo de Pollo PIKI Doypack 350g",
            "Alimento para Gato CHURU Pollo Pouch 56g",
            "Pierna de Pavo Metro x kg",
            "Pavo entero Metro x kg",
            "Pavo horneado",
            "Corazón de Pollo x kg",
        ):
            self.assertIsNone(resolver_entidad(titulo), titulo)

    def test_termino_especifico_gana_al_generico(self):
        self.assertEqual(resolver_entidad("Papa Huayro"),
                         "Papa huayro")


if __name__ == "__main__":
    unittest.main()
