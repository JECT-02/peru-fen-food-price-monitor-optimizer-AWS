import unittest

from src.silver_lambda import validar


def registro(producto: str, precio) -> dict:
    return {
        "canonical_food_id": "Arroz grano blanco",
        "producto_encontrado": producto,
        "fuente": "VTEX",
        "tienda": "plazavea",
        "fecha_ingesta": "2026-12-25T00:00:00",
        "precio_actual": precio,
        "precio_normal": precio,
        "precio_por_kg": precio,
        "precio_por_l": None,
        "tipo_presentacion": "peso_fijo",
        "moneda": "PEN",
        "presentacion": "und",
        "sku": f"sku-{producto}-{precio}",
        "ean": None,
        "disponible": True,
    }


class PruebasValidacionSilver(unittest.TestCase):
    def test_outlier_iqr_va_a_cuarentena(self):
        precios = [10.0, 10.0, 10.0, 10.0, 10.0, 90.0]
        registros = [registro("Arroz", p) for p in precios]
        validos, cuarentena = validar(registros)
        self.assertEqual(validos.height, 5)
        self.assertEqual(cuarentena.height, 1)
        self.assertEqual(cuarentena.row(0)[5], 90.0)

    def test_valores_dentro_de_los_cercos_permanecen(self):
        precios = [10.0, 10.0, 11.0, 12.0, 12.0, 13.0, 13.0]
        registros = [registro("Arroz", p) for p in precios]
        validos, cuarentena = validar(registros)
        self.assertEqual(validos.height, 7)
        self.assertEqual(cuarentena.height, 0)

    def test_grupo_sin_muestras_suficientes_no_marca_atipicos(self):
        registros = [registro("Arroz", 10.0), registro("Arroz", 90.0)]
        validos, cuarentena = validar(registros)
        self.assertEqual(validos.height, 2)
        self.assertEqual(cuarentena.height, 0)

    def test_nulos_y_negativos_siguen_en_cuarentena(self):
        registros = [registro("Arroz", None), registro("Arroz", -1.0)]
        validos, cuarentena = validar(registros)
        self.assertEqual(validos.height, 0)
        self.assertEqual(cuarentena.height, 2)

    def test_ventana_movil_marca_atipicos_con_historial(self):
        historial = [registro("Arroz", 10.0) for _ in range(10)]
        registros = [registro("Arroz", 90.0)]
        validos, cuarentena = validar(registros, historial=historial)
        self.assertEqual(validos.height, 0)
        self.assertEqual(cuarentena.height, 1)

    def test_mismo_canonico_agrupa_titulos_distintos(self):
        registros = [registro(f"Arroz marca {i}", 10.0)
                     for i in range(5)] + [registro("Arroz caro", 90.0)]
        validos, cuarentena = validar(registros)
        self.assertEqual(validos.height, 5)
        self.assertEqual(cuarentena.height, 1)

    def test_registros_vacios(self):
        validos, cuarentena = validar([])
        self.assertEqual(validos.height, 0)
        self.assertEqual(cuarentena.height, 0)


if __name__ == "__main__":
    unittest.main()
