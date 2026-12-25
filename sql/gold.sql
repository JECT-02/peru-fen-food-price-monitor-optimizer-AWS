INSERT INTO gold_metricas_diarias
SELECT
    canonical_food_id,
    fecha,
    precio_min,
    precio_max,
    precio_mediana,
    CAST(precio_min / NULLIF(lag(precio_min, 7) OVER (PARTITION BY canonical_food_id ORDER BY fecha), 0) - 1 AS decimal(8,4)) AS cambio_7d,
    CAST(precio_min / NULLIF(lag(precio_min, 30) OVER (PARTITION BY canonical_food_id ORDER BY fecha), 0) - 1 AS decimal(8,4)) AS cambio_30d,
    CAST(var_samp(precio_min) OVER (PARTITION BY canonical_food_id ORDER BY fecha ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS decimal(12,6)) AS varianza_movil,
    CAST(precio_min / avg(precio_min) OVER (PARTITION BY canonical_food_id ORDER BY fecha ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING) * 100 AS decimal(10,4)) AS indice_semanal,
    NULL AS brecha_mayorista_min
FROM (
    SELECT
        canonical_food_id,
        date(fecha_ingesta) AS fecha,
        min(precio_actual) AS precio_min,
        max(precio_actual) AS precio_max,
        approx_percentile(precio_actual, 0.5) AS precio_mediana
    FROM silver_precios
    GROUP BY canonical_food_id, date(fecha_ingesta)
);
