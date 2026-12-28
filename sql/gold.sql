MERGE INTO gold_metricas_diarias t
USING (
    WITH kg AS (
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
          AND year >= CAST(year(current_date) - 1 AS varchar)
          AND year <= CAST(year(current_date) AS varchar)
        GROUP BY canonical_food_id, date(fecha_ingesta)
    ),
    litro AS (
        SELECT
            canonical_food_id,
            date(fecha_ingesta) AS fecha,
            min(precio_por_l) AS precio_min,
            max(precio_por_l) AS precio_max,
            approx_percentile(precio_por_l, 0.5) AS precio_mediana,
            min_by(tienda, precio_por_l) AS fuente
        FROM silver_precios
        WHERE disponible = true
          AND precio_por_l IS NOT NULL
          AND year >= CAST(year(current_date) - 1 AS varchar)
          AND year <= CAST(year(current_date) AS varchar)
        GROUP BY canonical_food_id, date(fecha_ingesta)
    ),
    base AS (
        SELECT
            COALESCE(k.canonical_food_id, l.canonical_food_id) AS canonical_food_id,
            COALESCE(k.fecha, l.fecha) AS fecha,
            COALESCE(k.precio_min, l.precio_min) AS precio_min,
            COALESCE(k.precio_max, l.precio_max) AS precio_max,
            COALESCE(k.precio_mediana, l.precio_mediana) AS precio_mediana,
            COALESCE(k.fuente, l.fuente) AS fuente,
            CASE WHEN k.precio_min IS NOT NULL THEN 'kg' ELSE 'L' END AS unidad
        FROM kg k
        FULL OUTER JOIN litro l
          ON k.canonical_food_id = l.canonical_food_id
         AND k.fecha = l.fecha
    ),
    mayorista AS (
        SELECT
            mp.canonical_food_id,
            date(s.fecha_ingesta) AS fecha,
            min(s.precio_min) AS mayorista_min
        FROM silver_mayorista s
        JOIN gold_mapeo_mayorista mp
          ON lower(s.producto_sisap) = lower(mp.producto_sisap)
         AND lower(s.variedad) = lower(mp.variedad)
        WHERE s.year >= CAST(year(current_date) - 1 AS varchar)
          AND s.year <= CAST(year(current_date) AS varchar)
        GROUP BY mp.canonical_food_id, date(s.fecha_ingesta)
    ),
    ventanas AS (
        SELECT
            a.canonical_food_id,
            a.fecha,
            a.unidad,
            var_samp(CASE WHEN b.fecha >= date_add('day', -6, a.fecha)
                          THEN b.precio_min END) AS varianza_movil,
            avg(CASE WHEN b.fecha < a.fecha
                     THEN b.precio_min END) AS promedio_previo
        FROM base a
        JOIN base b
          ON b.canonical_food_id = a.canonical_food_id
         AND b.unidad = a.unidad
         AND b.fecha BETWEEN date_add('day', -7, a.fecha) AND a.fecha
        GROUP BY a.canonical_food_id, a.fecha, a.unidad
    )
    SELECT
        g.canonical_food_id,
        g.fecha,
        g.precio_min,
        g.precio_max,
        g.precio_mediana,
        g.fuente,
        g.unidad,
        CAST(g.precio_min / NULLIF(p7.precio_min, 0) - 1 AS decimal(8,4)) AS cambio_7d,
        CAST(g.precio_min / NULLIF(p30.precio_min, 0) - 1 AS decimal(8,4)) AS cambio_30d,
        CAST(v.varianza_movil AS decimal(12,6)) AS varianza_movil,
        CAST(g.precio_min / NULLIF(v.promedio_previo, 0) * 100 AS decimal(10,4)) AS indice_semanal,
        CASE WHEN g.unidad = 'kg' THEN
            CAST((g.precio_min * ${factor_margen}) / NULLIF(m.mayorista_min * ${factor_presentacion}, 0) - 1 AS decimal(8,4))
        ELSE NULL END AS brecha_mayorista_min
    FROM base g
    LEFT JOIN base p7
      ON p7.canonical_food_id = g.canonical_food_id
     AND p7.unidad = g.unidad
     AND p7.fecha = date_add('day', -7, g.fecha)
    LEFT JOIN base p30
      ON p30.canonical_food_id = g.canonical_food_id
     AND p30.unidad = g.unidad
     AND p30.fecha = date_add('day', -30, g.fecha)
    LEFT JOIN ventanas v
      ON v.canonical_food_id = g.canonical_food_id
     AND v.unidad = g.unidad
     AND v.fecha = g.fecha
    LEFT JOIN mayorista m
      ON m.canonical_food_id = g.canonical_food_id
     AND m.fecha = g.fecha
) s
ON t.canonical_food_id = s.canonical_food_id
   AND t.fecha = s.fecha
WHEN MATCHED THEN UPDATE SET
    precio_min = s.precio_min,
    precio_max = s.precio_max,
    precio_mediana = s.precio_mediana,
    fuente = s.fuente,
    unidad = s.unidad,
    cambio_7d = s.cambio_7d,
    cambio_30d = s.cambio_30d,
    varianza_movil = s.varianza_movil,
    indice_semanal = s.indice_semanal,
    brecha_mayorista_min = s.brecha_mayorista_min
WHEN NOT MATCHED THEN INSERT (
    canonical_food_id, fecha, precio_min, precio_max, precio_mediana, fuente,
    unidad, cambio_7d, cambio_30d, varianza_movil, indice_semanal,
    brecha_mayorista_min
) VALUES (
    s.canonical_food_id, s.fecha, s.precio_min, s.precio_max, s.precio_mediana,
    s.fuente, s.unidad, s.cambio_7d, s.cambio_30d, s.varianza_movil,
    s.indice_semanal, s.brecha_mayorista_min
);
