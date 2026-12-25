-- Mapeo mayorista (SISAP) hacia alimentos canonicos. Dato estatico que se
-- ejecuta una vez por ambiente. Se excluyen las presentaciones que SISAP no
-- cotiza por kilogramo (limon bolsa y cajon) y las variedades sin canonico.
CREATE TABLE IF NOT EXISTS gold_mapeo_mayorista (
    producto_sisap string,
    variedad string,
    canonical_food_id string,
    nota string
)
TBLPROPERTIES ('table_type' = 'ICEBERG');
