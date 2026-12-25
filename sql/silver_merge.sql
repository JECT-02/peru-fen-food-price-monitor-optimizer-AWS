MERGE INTO silver_precios t
USING (
    SELECT * FROM staging_precios WHERE fecha_ingesta = current_date
) s
ON t.canonical_food_id = s.canonical_food_id
   AND t.tienda = s.tienda
   AND t.fecha_ingesta = s.fecha_ingesta
WHEN MATCHED THEN UPDATE SET
    precio_actual = s.precio_actual,
    precio_normal = s.precio_normal,
    presentacion = s.presentacion,
    disponible = s.disponible
WHEN NOT MATCHED THEN INSERT (
    canonical_food_id, fuente, tienda, fecha_ingesta, precio_actual,
    precio_normal, moneda, presentacion, sku, disponible, year, month, day
) VALUES (
    s.canonical_food_id, s.fuente, s.tienda, s.fecha_ingesta, s.precio_actual,
    s.precio_normal, s.moneda, s.presentacion, s.sku, s.disponible,
    s.year, s.month, s.day
);
