CREATE TABLE IF NOT EXISTS gold_metricas_diarias (
    canonical_food_id string,
    fecha date,
    precio_min decimal(10,2),
    precio_max decimal(10,2),
    precio_mediana decimal(10,2),
    fuente string,
    unidad string,
    cambio_7d decimal(8,4),
    cambio_30d decimal(8,4),
    varianza_movil decimal(12,6),
    indice_semanal decimal(10,4),
    brecha_mayorista_min decimal(8,4)
)
LOCATION 's3://${lakehouse_bucket}/warehouse/gold_metricas_diarias'
TBLPROPERTIES ('table_type' = 'ICEBERG');
