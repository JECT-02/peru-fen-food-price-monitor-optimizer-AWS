CREATE TABLE IF NOT EXISTS silver_mayorista (
    producto_sisap string,
    variedad string,
    mercado string,
    fecha_dato date,
    fecha_ingesta timestamp,
    precio_min decimal(10,2),
    precio_prom decimal(10,2),
    precio_max decimal(10,2),
    year string,
    month string,
    day string
)
PARTITIONED BY (year, month, day)
LOCATION 's3://${lakehouse_bucket}/warehouse/silver_mayorista'
TBLPROPERTIES ('table_type' = 'ICEBERG');
