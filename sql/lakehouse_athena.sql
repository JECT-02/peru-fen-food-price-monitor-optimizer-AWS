-- Silver: tabla Iceberg de precios normalizados (se crea y escribe via Athena SQL)
CREATE TABLE IF NOT EXISTS silver_precios (
    canonical_food_id string,
    fuente string,
    tienda string,
    fecha_ingesta timestamp,
    precio_actual decimal(10,2),
    precio_normal decimal(10,2),
    moneda string,
    presentacion string,
    sku string,
    disponible boolean
)
PARTITIONED BY (year string, month string, day string)
TBLPROPERTIES ('table_type' = 'ICEBERG');

CREATE TABLE IF NOT EXISTS silver_mayorista (
    producto_sisap string,
    variedad string,
    mercado string,
    fecha_dato date,
    precio_min decimal(10,2),
    precio_prom decimal(10,2),
    precio_max decimal(10,2)
)
TBLPROPERTIES ('table_type' = 'ICEBERG');

-- Upsert diario de Silver desde staging (corrido por Step Functions)
MERGE INTO silver_precios t
USING (
    SELECT * FROM staging_precios WHERE fecha_ingesta = current_date
) s
ON t.canonical_food_id = s.canonical_food_id
   AND t.tienda = s.tienda
   AND t.fecha_ingesta = s.fecha_ingesta
WHEN MATCHED THEN UPDATE SET
    precio_actual = s.precio_actual,
    precio_normal = s.precio_normal,
    presentacion = s.presentacion,
    disponible = s.disponible
WHEN NOT MATCHED THEN INSERT (
    canonical_food_id, fuente, tienda, fecha_ingesta, precio_actual,
    precio_normal, moneda, presentacion, sku, disponible, year, month, day
) VALUES (
    s.canonical_food_id, s.fuente, s.tienda, s.fecha_ingesta, s.precio_actual,
    s.precio_normal, s.moneda, s.presentacion, s.sku, s.disponible,
    s.year, s.month, s.day
);

-- Gold: metricas diarias por alimento canonico
CREATE TABLE IF NOT EXISTS gold_metricas_diarias (
    canonical_food_id string,
    fecha date,
    precio_min decimal(10,2),
    precio_max decimal(10,2),
    precio_mediana decimal(10,2),
    cambio_7d decimal(8,4),
    cambio_30d decimal(8,4),
    varianza_movil decimal(12,6),
    indice_semanal decimal(10,4),
    brecha_mayorista_min decimal(8,4)
)
TBLPROPERTIES ('table_type' = 'ICEBERG');

INSERT INTO gold_metricas_diarias
SELECT
    canonical_food_id,
    date(fecha_ingesta) AS fecha,
    min(precio_actual) AS precio_min,
    max(precio_actual) AS precio_max,
    approx_percentile(precio_actual, 0.5) AS precio_mediana,
    null AS cambio_7d,
    null AS cambio_30d,
    null AS varianza_movil,
    null AS indice_semanal,
    null AS brecha_mayorista_min
FROM silver_precios
GROUP BY canonical_food_id, date(fecha_ingesta);
