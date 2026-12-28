CREATE TABLE IF NOT EXISTS gold_mapeo_mayorista (
    producto_sisap string,
    variedad string,
    canonical_food_id string,
    nota string
)
LOCATION 's3://${lakehouse_bucket}/warehouse/gold_mapeo_mayorista'
TBLPROPERTIES ('table_type' = 'ICEBERG');
