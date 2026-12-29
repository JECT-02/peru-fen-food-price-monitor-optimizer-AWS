import importlib.util
import json
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

ESPEC = importlib.util.spec_from_file_location(
    "cargar_desperdicio", RAIZ / "scripts" / "cargar_desperdicio.py")
MODULO = importlib.util.module_from_spec(ESPEC)
ESPEC.loader.exec_module(MODULO)

EXTRACCION = json.loads((RAIZ / "docs" / "tafera_parte_comestible.json")
                        .read_text(encoding="utf-8"))
CATALOGO = json.loads((RAIZ / "data" / "catalogo_nutricional.json")
                      .read_text(encoding="utf-8"))


class PruebasDesperdicio(unittest.TestCase):
    def test_decisiones_usan_valores_de_la_extraccion(self):
        indice = {a["codigo"]: a for a in EXTRACCION}
        for nombre, (codigo, pct, _) in MODULO.DECISIONES.items():
            if codigo is None:
                self.assertEqual(pct, 0.0, nombre)
                continue
            fila = indice[codigo]
            self.assertEqual(float(fila["parte_comestible_pct"]), pct,
                             f"{nombre} / {codigo}")

    def test_sin_dato_no_descarta_alimento(self):
        for nombre, (codigo, pct, _) in MODULO.DECISIONES.items():
            if codigo is None:
                self.assertEqual(pct, 0.0,
                                 f"{nombre} sin dato debe usar 0.0")

    def test_catalogo_exportado_coincide_con_decisiones(self):
        catalogo = {a["nombre"]: a for a in CATALOGO["alimentos"]}
        for nombre, (codigo, pct, _) in MODULO.DECISIONES.items():
            esperado = round(1.0 - pct / 100.0, 4) if codigo else 0.0
            self.assertAlmostEqual(
                float(catalogo[nombre]["desperdicio"]), esperado, places=4,
                msg=nombre)

    def test_valores_conocidos_de_la_tabla(self):
        catalogo = {a["nombre"]: a for a in CATALOGO["alimentos"]}
        self.assertAlmostEqual(
            float(catalogo["Papa blanca"]["desperdicio"]), 0.11, places=4)
        self.assertAlmostEqual(
            float(catalogo["Aji fresco"]["desperdicio"]), 0.21, places=4)
        self.assertAlmostEqual(
            float(catalogo["Pollo entero"]["desperdicio"]), 0.34, places=4)
        self.assertAlmostEqual(
            float(catalogo["Pechuga de pollo"]["desperdicio"]), 0.0, places=4)
        self.assertAlmostEqual(
            float(catalogo["Limon"]["desperdicio"]), 0.52, places=4)
        self.assertAlmostEqual(
            float(catalogo["Huevos"]["desperdicio"]), 0.12, places=4)
        self.assertEqual(float(catalogo["Arroz grano blanco"]["desperdicio"]),
                         0.0)

    def test_extraccion_cubre_alimentos_con_dato_en_rango(self):
        for a in EXTRACCION:
            pct = a["parte_comestible_pct"]
            if pct is not None:
                self.assertGreaterEqual(pct, 1.0, a["codigo"])
                self.assertLessEqual(pct, 100.0, a["codigo"])


if __name__ == "__main__":
    unittest.main()
