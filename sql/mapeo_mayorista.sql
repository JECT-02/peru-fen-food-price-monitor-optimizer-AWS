MERGE INTO gold_mapeo_mayorista t
USING (SELECT * FROM (VALUES
    ('Aji Fresco', 'Aji Escabeche', 'Aji fresco', 'aji fresco generico'),
    ('Aji Fresco', 'Aji Montaña', 'Aji fresco', 'aji fresco generico'),
    ('Aji Fresco', 'Aji Rocoto', 'Aji fresco', 'aji fresco generico'),
    ('Ajo', 'Ajo Criollo O Napuri', 'Ajo', 'ajo entero'),
    ('Ajo', 'Ajo Morado', 'Ajo', 'ajo entero'),
    ('Apio', 'Apio', 'Apio', 'apio entero'),
    ('Arveja Grano Verde', 'Arveja Verde Americana', 'Arveja grano verde', 'grano verde'),
    ('Arveja Grano Verde', 'Arveja Verde Blanca Serrana', 'Arveja grano verde', 'grano verde'),
    ('Beterraga', 'Beterraga', 'Beterraga', 'unidad entera'),
    ('Camote', 'Camote Amarillo', 'Camote', 'camote amarillo'),
    ('Camote', 'Camote Morado', 'Camote', 'camote morado mismo canonico'),
    ('Cebolla', 'Cebolla Cabeza Blanca', 'Cebolla de cabeza', 'cebolla de cabeza'),
    ('Cebolla', 'Cebolla Cabeza Roja', 'Cebolla de cabeza', 'cebolla de cabeza'),
    ('Choclo', 'Choclo ( Tipo Cusco)', 'Choclo', 'choclo cusco'),
    ('Espinaca', 'Espinaca', 'Espinaca', 'espinaca'),
    ('Haba Grano Verde', 'Haba Verde Serrana', 'Haba grano verde', 'grano verde serrano'),
    ('Lechuga', 'Lechuga Americana', 'Lechuga', 'lechuga americana'),
    ('Lechuga', 'Lechuga Criolla Seda', 'Lechuga', 'lechuga criolla'),
    ('Lechuga', 'Lechuga Romana Hidroponica', 'Lechuga', 'lechuga romana'),
    ('Manzana', 'Manzana Cte / Para Agua', 'Manzana', 'manzana corriente'),
    ('Olluco', 'Olluco Largo', 'Olluco', 'olluco largo'),
    ('Papa', 'Papa Amarilla', 'Papa amarilla', 'papa amarilla'),
    ('Papa', 'Papa Blanca', 'Papa blanca', 'papa blanca'),
    ('Papa', 'Papa Huayro', 'Papa huayro', 'papa huayro'),
    ('Tomate', 'Tomate', 'Tomate', 'tomate'),
    ('Vainita', 'Vainita Americana', 'Vainita', 'vainita americana'),
    ('Yuca', 'Yuca Amarilla', 'Yuca', 'yuca amarilla'),
    ('Zanahoria', 'Zanahoria', 'Zanahoria', 'zanahoria'),
    ('Zapallo', 'Zapallo Macre', 'Zapallo macre', 'zapallo macre')
) AS v(producto_sisap, variedad, canonical_food_id, nota)) s
ON t.producto_sisap = s.producto_sisap
   AND t.variedad = s.variedad
WHEN MATCHED THEN UPDATE SET
    canonical_food_id = s.canonical_food_id,
    nota = s.nota
WHEN NOT MATCHED THEN INSERT (
    producto_sisap, variedad, canonical_food_id, nota
) VALUES (s.producto_sisap, s.variedad, s.canonical_food_id, s.nota);
