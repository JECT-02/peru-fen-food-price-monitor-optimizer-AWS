-- Staging: tablas externas de Parquet escritas por el Lambda Silver.
-- Reemplazar REEMPLAZAR-BUCKET-STAGING por el bucket de staging del ambiente
-- y ejecutar MSCK REPAIR TABLE tras cada carga nueva de particiones.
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
LOCATION 's3://REEMPLAZAR-BUCKET-STAGING/staging/';

CREATE EXTERNAL TABLE IF NOT EXISTS staging_mayorista (
    producto_sisap string,
    variedad string,
    mercado string,
    fecha_dato string,
    precio_min double,
    precio_prom double,
    precio_max double,
    ingesta string
)
PARTITIONED BY (year string, month string, day string, hour string)
STORED AS PARQUET
LOCATION 's3://REEMPLAZAR-BUCKET-STAGING/staging_mayorista/';
