import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SQL = RAIZ / "sql"


def leer(nombre: str) -> str:
    return (SQL / nombre).read_text(encoding="utf-8")


class PruebasSqlLakehouse(unittest.TestCase):
    def test_archivos_de_enunciados_existen(self):
        esperados = ("silver_precios_ddl.sql", "silver_mayorista_ddl.sql",
                     "silver_merge.sql", "gold_ddl.sql", "gold.sql",
                     "carga_dynamodb.sql", "staging_precios_ddl.sql",
                     "staging_mayorista_ddl.sql", "silver_merge_mayorista.sql",
                     "mapeo_mayorista_ddl.sql", "mapeo_mayorista.sql")
        for nombre in esperados:
            self.assertTrue((SQL / nombre).is_file(), nombre)
            self.assertTrue(leer(nombre).strip(), f"{nombre} vacio")
        self.assertFalse((SQL / "gold_limpieza.sql").exists())

    def test_ddl_iceberg_usa_location_del_warehouse(self):
        for nombre in ("silver_precios_ddl.sql", "silver_mayorista_ddl.sql",
                       "gold_ddl.sql", "mapeo_mayorista_ddl.sql"):
            sql = leer(nombre)
            self.assertIn("s3://${lakehouse_bucket}/warehouse/", sql, nombre)
        mayorista = leer("silver_mayorista_ddl.sql")
        self.assertIn("PARTITIONED BY (year, month, day)", mayorista)
        self.assertIn("year string", mayorista)
        self.assertIn("fecha_ingesta timestamp", mayorista)

    def test_gold_es_merge_idempotente(self):
        sql = leer("gold.sql")
        self.assertIn("MERGE INTO gold_metricas_diarias", sql)
        self.assertIn("WHEN MATCHED THEN UPDATE", sql)
        self.assertIn("WHEN NOT MATCHED THEN INSERT", sql)

    def test_gold_calcula_cambios_por_fecha_calendario(self):
        sql = leer("gold.sql")
        self.assertIn("date_add('day', -7, g.fecha)", sql)
        self.assertIn("date_add('day', -30, g.fecha)", sql)
        self.assertIn("var_samp", sql)
        self.assertIn("promedio_previo", sql)
        self.assertIn("indice_semanal", sql)
        self.assertNotIn("lag(g.precio_min, 7)", sql)
        self.assertNotIn("lag(g.precio_min, 30)", sql)

    def test_gold_incluye_litros_y_filtra_particiones(self):
        sql = leer("gold.sql")
        self.assertIn("precio_por_l", sql)
        self.assertIn("FULL OUTER JOIN", sql)
        self.assertIn("unidad", sql)
        self.assertIn("year >= CAST(year(current_date) - 1 AS varchar)", sql)
        self.assertIn("year <= CAST(year(current_date) AS varchar)", sql)
        self.assertIn("date(s.fecha_ingesta)", sql)
        self.assertIn("m.fecha = g.fecha", sql)

    def test_silver_merge_usa_particiones_con_cero_inicial(self):
        for archivo in ("silver_merge.sql", "silver_merge_mayorista.sql"):
            sql = leer(archivo)
            self.assertIn(
                "lpad(CAST(month(current_date) AS varchar), 2, '0')", sql)
            self.assertIn(
                "lpad(CAST(day(current_date) AS varchar), 2, '0')", sql)
        retail = leer("silver_merge.sql")
        self.assertIn("COALESCE(t.sku, '')", retail)
        self.assertIn("COALESCE(s.sku, '')", retail)
        self.assertIn("COALESCE(t.presentacion, '')", retail)
        self.assertNotIn("AND disponible = true", retail)
        self.assertIn("disponible = s.disponible", retail)
        self.assertIn("WHERE disponible = true", leer("gold.sql"))
        mayorista = leer("silver_merge_mayorista.sql")
        self.assertIn("from_iso8601_timestamp(ingesta)", mayorista)
        self.assertIn("fecha_ingesta = s.fecha_ingesta", mayorista)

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
        self.assertIn("ROW_NUMBER() OVER", sql)
        self.assertIn("WHERE fila = 1", sql)

    def test_merge_mayorista_y_brecha_con_mapeo(self):
        sql = leer("silver_merge_mayorista.sql")
        self.assertIn("MERGE INTO silver_mayorista", sql)
        brecha = leer("gold.sql")
        self.assertIn("JOIN gold_mapeo_mayorista", brecha)
        self.assertIn("${factor_margen}", brecha)
        self.assertIn("${factor_presentacion}", brecha)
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
