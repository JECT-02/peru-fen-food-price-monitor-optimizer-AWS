CREATE EXTERNAL TABLE IF NOT EXISTS staging_precios (
    canonical_food_id string,
    producto_encontrado string,
    fuente string,
    tienda string,
    fecha_ingesta string,
    precio_actual double,
    precio_normal double,
    precio_por_kg double,
    precio_por_l double,
    tipo_presentacion string,
    moneda string,
    presentacion string,
    sku string,
    ean string,
    disponible boolean
)
PARTITIONED BY (year string, month string, day string, hour string)
STORED AS PARQUET
LOCATION 's3://${staging_bucket}/staging/';
