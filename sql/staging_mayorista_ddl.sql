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
LOCATION 's3://${staging_bucket}/staging_mayorista/';
