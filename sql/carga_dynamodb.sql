SELECT
    canonical_food_id,
    fecha,
    precio_min,
    precio_max,
    precio_mediana,
    fuente,
    unidad,
    cambio_7d,
    cambio_30d
FROM gold_metricas_diarias
WHERE fecha >= current_date - interval '365' day
ORDER BY canonical_food_id, fecha
;
