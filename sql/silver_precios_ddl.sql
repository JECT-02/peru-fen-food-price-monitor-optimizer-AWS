CREATE TABLE IF NOT EXISTS silver_precios (
    canonical_food_id string,
    fuente string,
    tienda string,
    fecha_ingesta timestamp,
    precio_actual decimal(10,2),
    precio_normal decimal(10,2),
    precio_por_kg decimal(10,2),
    precio_por_l decimal(10,2),
    tipo_presentacion string,
    moneda string,
    presentacion string,
    sku string,
    disponible boolean,
    year string,
    month string,
    day string
)
PARTITIONED BY (year, month, day)
LOCATION 's3://${lakehouse_bucket}/warehouse/silver_precios'
TBLPROPERTIES ('table_type' = 'ICEBERG');
