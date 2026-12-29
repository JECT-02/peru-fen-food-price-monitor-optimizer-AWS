MERGE INTO silver_precios t
USING (
    SELECT
        canonical_food_id,
        fuente,
        tienda,
        fecha_ingesta,
        precio_actual,
        precio_normal,
        precio_por_kg,
        precio_por_l,
        tipo_presentacion,
        presentacion,
        sku,
        disponible,
        year,
        month,
        day
    FROM (
        SELECT
            canonical_food_id,
            fuente,
            tienda,
            from_iso8601_timestamp(fecha_ingesta) AS fecha_ingesta,
            CAST(precio_actual AS decimal(10,2)) AS precio_actual,
            CAST(precio_normal AS decimal(10,2)) AS precio_normal,
            CAST(precio_por_kg AS decimal(10,2)) AS precio_por_kg,
            CAST(precio_por_l AS decimal(10,2)) AS precio_por_l,
            tipo_presentacion,
            presentacion,
            sku,
            disponible,
            year,
            month,
            day,
            ROW_NUMBER() OVER (
                PARTITION BY
                    canonical_food_id,
                    tienda,
                    from_iso8601_timestamp(fecha_ingesta),
                    COALESCE(sku, ''),
                    COALESCE(presentacion, '')
                ORDER BY
                    CASE WHEN disponible THEN 0 ELSE 1 END,
                    precio_actual DESC,
                    precio_normal DESC,
                    precio_por_kg DESC,
                    precio_por_l DESC
            ) AS fila
        FROM staging_precios
        WHERE year = CAST(year(current_date) AS varchar)
          AND month = lpad(CAST(month(current_date) AS varchar), 2, '0')
          AND day = lpad(CAST(day(current_date) AS varchar), 2, '0')
    ) origen
    WHERE fila = 1
) s
ON t.canonical_food_id = s.canonical_food_id
   AND t.tienda = s.tienda
   AND t.fecha_ingesta = s.fecha_ingesta
   AND COALESCE(t.sku, '') = COALESCE(s.sku, '')
   AND COALESCE(t.presentacion, '') = COALESCE(s.presentacion, '')
WHEN MATCHED THEN UPDATE SET
    precio_actual = s.precio_actual,
    precio_normal = s.precio_normal,
    precio_por_kg = s.precio_por_kg,
    precio_por_l = s.precio_por_l,
    tipo_presentacion = s.tipo_presentacion,
    disponible = s.disponible
WHEN NOT MATCHED THEN INSERT (
    canonical_food_id, fuente, tienda, fecha_ingesta, precio_actual,
    precio_normal, precio_por_kg, precio_por_l, tipo_presentacion, moneda,
    presentacion, sku, disponible, year, month, day
) VALUES (
    s.canonical_food_id, s.fuente, s.tienda, s.fecha_ingesta, s.precio_actual,
    s.precio_normal, s.precio_por_kg, s.precio_por_l, s.tipo_presentacion,
    'PEN', s.presentacion, s.sku, s.disponible,
    s.year, s.month, s.day
);
