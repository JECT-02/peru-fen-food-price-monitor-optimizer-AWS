-- Mantenimiento Iceberg: ejecutar semanalmente en el workgroup del ambiente.
-- Reduce archivos pequenos (OPTIMIZE) y borra snapshots viejos (VACUUM).
OPTIMIZE silver_precios;
OPTIMIZE silver_mayorista;
OPTIMIZE gold_metricas_diarias;
OPTIMIZE gold_mapeo_mayorista;
VACUUM silver_precios;
VACUUM silver_mayorista;
VACUUM gold_metricas_diarias;
VACUUM gold_mapeo_mayorista;
