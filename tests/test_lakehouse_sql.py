import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SQL = RAIZ / "sql"


def leer(nombre: str) -> str:
    return (SQL / nombre).read_text(encoding="utf-8")


class PruebasSqlLakehouse(unittest.TestCase):
    def test_archivos_de_enunciados_existen(self):
        esperados = ("silver_ddl.sql", "silver_merge.sql", "gold_ddl.sql",
                     "gold_limpieza.sql", "gold.sql", "carga_dynamodb.sql",
                     "staging_ddl.sql", "silver_merge_mayorista.sql",
                     "mapeo_mayorista_ddl.sql", "mapeo_mayorista.sql")
        for nombre in esperados:
            self.assertTrue((SQL / nombre).is_file(), nombre)
            self.assertTrue(leer(nombre).strip(), f"{nombre} vacio")

    def test_gold_limpieza_vacia_la_tabla(self):
        self.assertIn("DELETE FROM gold_metricas_diarias", leer("gold_limpieza.sql"))

    def test_gold_calcula_cambios_con_lag(self):
        sql = leer("gold.sql")
        self.assertIn("lag(g.precio_min, 7)", sql)
        self.assertIn("lag(g.precio_min, 30)", sql)
        self.assertIn("var_samp(g.precio_min)", sql)
        self.assertIn("indice_semanal", sql)
        self.assertNotIn("null AS cambio_7d", sql)

    def test_carga_dynamodb_filtros(self):
        sql = leer("carga_dynamodb.sql")
        self.assertIn("WHERE fecha >= current_date - interval '365' day", sql)
        for columna in ("cambio_7d", "cambio_30d", "precio_mediana"):
            self.assertIn(columna, sql)

    def test_silver_merge_es_upsert_diario(self):
        sql = leer("silver_merge.sql")
        self.assertIn("MERGE INTO silver_precios", sql)
        self.assertIn("current_date", sql)
        self.assertIn("from_iso8601_timestamp", sql)

    def test_merge_mayorista_y_brecha_con_mapeo(self):
        sql = leer("silver_merge_mayorista.sql")
        self.assertIn("MERGE INTO silver_mayorista", sql)
        brecha = leer("gold.sql")
        self.assertIn("JOIN gold_mapeo_mayorista", brecha)
        self.assertIn("factor_margen", brecha)
        self.assertIn("factor_presentacion", brecha)
        self.assertNotIn("NULL AS brecha_mayorista_min", brecha)

    def test_mapeo_mayorista_sin_presentaciones_no_kg(self):
        mapeo = leer("mapeo_mayorista.sql")
        filas = re.findall(r"\('(Aji Fresco|Ajo|Apio|Arveja Grano Verde|"
                           r"Beterraga|Camote|Cebolla|Choclo|Espinaca|"
                           r"Haba Grano Verde|Lechuga|Manzana|Olluco|Papa|"
                           r"Tomate|Vainita|Yuca|Zanahoria|Zapallo)', "
                           r"'[^']+', '[^']+'", mapeo)
        self.assertEqual(len(filas), 29)
        self.assertNotIn("Cebolla China", mapeo)
        self.assertNotIn("Limon Sutil", mapeo)
        self.assertNotIn("Zapallo Italiano", mapeo)
        self.assertNotIn("Zapallo Loche", mapeo)


if __name__ == "__main__":
    unittest.main()
