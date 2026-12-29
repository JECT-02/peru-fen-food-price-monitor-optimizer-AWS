MERGE INTO silver_mayorista t
USING (
    SELECT
        producto_sisap,
        variedad,
        mercado,
        CAST(fecha_dato AS date) AS fecha_dato,
        from_iso8601_timestamp(ingesta) AS fecha_ingesta,
        CAST(precio_min AS decimal(10,2)) AS precio_min,
        CAST(precio_prom AS decimal(10,2)) AS precio_prom,
        CAST(precio_max AS decimal(10,2)) AS precio_max,
        year,
        month,
        day
    FROM (
        SELECT
            producto_sisap,
            variedad,
            mercado,
            fecha_dato,
            ingesta,
            precio_min,
            precio_prom,
            precio_max,
            year,
            month,
            day,
            ROW_NUMBER() OVER (
                PARTITION BY producto_sisap, variedad, mercado, fecha_dato
                ORDER BY ingesta DESC
            ) AS rn
        FROM staging_mayorista
        WHERE year = CAST(year(current_date) AS varchar)
          AND month = lpad(CAST(month(current_date) AS varchar), 2, '0')
          AND day = lpad(CAST(day(current_date) AS varchar), 2, '0')
    )
    WHERE rn = 1
) s
ON t.producto_sisap = s.producto_sisap
   AND t.variedad = s.variedad
   AND t.mercado = s.mercado
   AND t.fecha_dato = s.fecha_dato
WHEN MATCHED THEN UPDATE SET
    fecha_ingesta = s.fecha_ingesta,
    precio_min = s.precio_min,
    precio_prom = s.precio_prom,
    precio_max = s.precio_max
WHEN NOT MATCHED THEN INSERT (
    producto_sisap, variedad, mercado, fecha_dato, fecha_ingesta,
    precio_min, precio_prom, precio_max, year, month, day
) VALUES (
    s.producto_sisap, s.variedad, s.mercado, s.fecha_dato, s.fecha_ingesta,
    s.precio_min, s.precio_prom, s.precio_max, s.year, s.month, s.day
);
