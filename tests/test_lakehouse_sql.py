import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SQL = RAIZ / "sql"


def leer(nombre: str) -> str:
    return (SQL / nombre).read_text(encoding="utf-8")


class PruebasSqlLakehouse(unittest.TestCase):
    def test_archivos_de_enunciados_existen(self):
        esperados = ("silver_ddl.sql", "silver_merge.sql", "gold_ddl.sql",
                     "gold_limpieza.sql", "gold.sql", "carga_dynamodb.sql")
        for nombre in esperados:
            self.assertTrue((SQL / nombre).is_file(), nombre)
            self.assertTrue(leer(nombre).strip(), f"{nombre} vacio")

    def test_gold_limpieza_vacia_la_tabla(self):
        self.assertIn("DELETE FROM gold_metricas_diarias", leer("gold_limpieza.sql"))

    def test_gold_calcula_cambios_con_lag(self):
        sql = leer("gold.sql")
        self.assertIn("lag(precio_min, 7)", sql)
        self.assertIn("lag(precio_min, 30)", sql)
        self.assertIn("var_samp(precio_min)", sql)
        self.assertIn("indice_semanal", sql)
        self.assertNotIn("null AS cambio_7d", sql)

    def test_carga_dynamodb_filtros(self):
        sql = leer("carga_dynamodb.sql")
        self.assertIn("WHERE fecha = current_date", sql)
        for columna in ("cambio_7d", "cambio_30d", "precio_mediana"):
            self.assertIn(columna, sql)

    def test_silver_merge_es_upsert_diario(self):
        sql = leer("silver_merge.sql")
        self.assertIn("MERGE INTO silver_precios", sql)
        self.assertIn("current_date", sql)


if __name__ == "__main__":
    unittest.main()
