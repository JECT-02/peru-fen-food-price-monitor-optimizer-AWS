import unittest

from src.sisap_core import esquema_inesperado, parsear_tabla

TABLA_PAPA = (
    "<table><tr class=encabezado><td>Producto</td>"
    "<td>Variedad</td>"
    '<td class=numero>Precio M&aacute;ximo <br/><small>(S/. x Kg., S/. x Lt. o S/. x Unid.)</small></td>'
    "</tr>"
    '<tr class=contenido><td rowspan=3>Papa</td><td>Papa Amarilla</td><td class=numero>4.50</td></tr>'
    '<tr class=contenido><td>Papa Blanca</td><td class=numero>2.80</td></tr>'
    '<tr class=contenido><td>Papa Canchan</td><td class=numero>...</td></tr>'
    "</table>"
)


class PruebasParserSisap(unittest.TestCase):
    def test_parsea_filas_con_producto_y_variedad(self):
        registros = parsear_tabla(TABLA_PAPA)
        self.assertEqual(len(registros), 3)
        self.assertEqual(registros[0]["producto_sisap"], "Papa")
        self.assertEqual(registros[0]["variedad"], "Papa Amarilla")
        self.assertEqual(registros[0]["max"], 4.50)

    def test_filas_siguientes_sin_producto(self):
        registros = parsear_tabla(TABLA_PAPA)
        self.assertEqual(registros[1]["variedad"], "Papa Blanca")
        self.assertEqual(registros[1]["producto_sisap"], "Papa")

    def test_celda_invalida_queda_nula(self):
        registros = parsear_tabla(TABLA_PAPA)
        self.assertIsNone(registros[2]["max"])


    def test_esquema_inesperado_detecta_cambio_de_columnas(self):
        self.assertFalse(esquema_inesperado(TABLA_PAPA))
        self.assertTrue(esquema_inesperado(
            "<table><tr class=encabezado><td>Producto</td>"
            "<td class=numero>Otro Dato</td></tr></table>"))
        self.assertTrue(esquema_inesperado(
            "<table><tr class=contenido><td>Papa</td>"
            "<td class=numero>4.50</td></tr></table>"))
        self.assertFalse(esquema_inesperado("<p>sin resultados</p>"))


if __name__ == "__main__":
    unittest.main()
