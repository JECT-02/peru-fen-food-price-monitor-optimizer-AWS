INSERT INTO gold_metricas_diarias
SELECT
    g.canonical_food_id,
    g.fecha,
    g.precio_min,
    g.precio_max,
    g.precio_mediana,
    g.fuente,
    CAST(g.precio_min / NULLIF(lag(g.precio_min, 7) OVER (PARTITION BY g.canonical_food_id ORDER BY g.fecha), 0) - 1 AS decimal(8,4)) AS cambio_7d,
    CAST(g.precio_min / NULLIF(lag(g.precio_min, 30) OVER (PARTITION BY g.canonical_food_id ORDER BY g.fecha), 0) - 1 AS decimal(8,4)) AS cambio_30d,
    CAST(var_samp(g.precio_min) OVER (PARTITION BY g.canonical_food_id ORDER BY g.fecha ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS decimal(12,6)) AS varianza_movil,
    CAST(g.precio_min / avg(g.precio_min) OVER (PARTITION BY g.canonical_food_id ORDER BY g.fecha ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING) * 100 AS decimal(10,4)) AS indice_semanal,
    CAST((g.precio_min * f.factor_margen) / NULLIF(m.mayorista_min * f.factor_presentacion, 0) - 1 AS decimal(8,4)) AS brecha_mayorista_min
FROM (
    SELECT
        canonical_food_id,
        date(fecha_ingesta) AS fecha,
        min(precio_por_kg) AS precio_min,
        max(precio_por_kg) AS precio_max,
        approx_percentile(precio_por_kg, 0.5) AS precio_mediana,
        min_by(tienda, precio_por_kg) AS fuente
    FROM silver_precios
    WHERE disponible = true
      AND precio_por_kg IS NOT NULL
    GROUP BY canonical_food_id, date(fecha_ingesta)
) g
LEFT JOIN (
    SELECT
        mp.canonical_food_id,
        s.fecha_dato,
        min(s.precio_min) AS mayorista_min
    FROM silver_mayorista s
    JOIN gold_mapeo_mayorista mp
      ON lower(s.producto_sisap) = lower(mp.producto_sisap)
     AND lower(s.variedad) = lower(mp.variedad)
    GROUP BY mp.canonical_food_id, s.fecha_dato
) m
  ON g.canonical_food_id = m.canonical_food_id
 AND g.fecha = m.fecha_dato
CROSS JOIN (
    SELECT
        CAST(1.0 AS double) AS factor_presentacion,
        CAST(1.0 AS double) AS factor_margen
) f;
