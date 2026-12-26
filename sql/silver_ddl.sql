-- Silver: tabla Iceberg de precios normalizados (se crea via Athena SQL)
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
