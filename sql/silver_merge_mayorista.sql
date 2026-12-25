MERGE INTO silver_mayorista t
USING (
    SELECT
        producto_sisap,
        variedad,
        mercado,
        CAST(fecha_dato AS date) AS fecha_dato,
        CAST(precio_min AS decimal(10,2)) AS precio_min,
        CAST(precio_prom AS decimal(10,2)) AS precio_prom,
        CAST(precio_max AS decimal(10,2)) AS precio_max
    FROM staging_mayorista
    WHERE year = CAST(year(current_date) AS string)
      AND month = CAST(month(current_date) AS string)
      AND day = CAST(day(current_date) AS string)
) s
ON t.producto_sisap = s.producto_sisap
   AND t.variedad = s.variedad
   AND t.mercado = s.mercado
   AND t.fecha_dato = s.fecha_dato
WHEN MATCHED THEN UPDATE SET
    precio_min = s.precio_min,
    precio_prom = s.precio_prom,
    precio_max = s.precio_max
WHEN NOT MATCHED THEN INSERT (
    producto_sisap, variedad, mercado, fecha_dato, precio_min, precio_prom,
    precio_max
) VALUES (
    s.producto_sisap, s.variedad, s.mercado, s.fecha_dato, s.precio_min,
    s.precio_prom, s.precio_max
);
