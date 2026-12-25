import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parents[1]
RECETARIO = RAIZ / "data" / "recetario.json"

NUEVAS = [
    ("Quinua con camote", {"Quinua": 250, "Camote": 400, "Aceite vegetal": 20, "Azucar comercial": 30}),
    ("Avena con platano", {"Avena": 200, "Platano": 300, "Azucar comercial": 40}),
    ("Quinua con manzana", {"Quinua": 250, "Manzana": 300, "Azucar comercial": 30}),
    ("Pan con queso y palta", {"Pan frances": 350, "Queso fresco": 200, "Palta fuerte": 150}),
    ("Mazamorra de camote", {"Camote": 600, "Azucar comercial": 80, "Avena": 60}),
    ("Platano frito con queso", {"Platano": 400, "Queso fresco": 150, "Aceite vegetal": 30}),
    ("Quinua con naranja", {"Quinua": 250, "Naranja": 400, "Azucar comercial": 30}),
    ("Cafe con pan y mango", {"Cafe": 25, "Pan frances": 300, "Mango": 300}),
    ("Naranja con galletas de avena", {"Naranja": 400, "Avena": 150, "Azucar comercial": 50, "Aceite vegetal": 30}),
    ("Palta con tomate y pan", {"Palta fuerte": 200, "Tomate": 150, "Pan frances": 350, "Aceite vegetal": 15}),
    ("Sopa de garbanzos", {"Garbanzo": 400, "Cebolla de cabeza": 150, "Zanahoria": 200, "Ajo": 15, "Aceite vegetal": 30}),
    ("Sopa de habas verdes", {"Haba grano verde": 400, "Papa blanca": 400, "Cebolla de cabeza": 150, "Ajo": 10, "Aceite vegetal": 30}),
    ("Sopa criolla de fideos", {"Fideos tallarin": 300, "Tomate": 200, "Cebolla de cabeza": 150, "Aji fresco": 20, "Ajo": 10, "Aceite vegetal": 30}),
    ("Chupe de zapallo con queso", {"Zapallo macre": 500, "Papa amarilla": 300, "Queso fresco": 150, "Cebolla de cabeza": 100, "Lechuga": 100}),
    ("Sopa de olluco con aji", {"Olluco": 500, "Cebolla de cabeza": 100, "Aji fresco": 20, "Ajo": 10, "Aceite vegetal": 25}),
    ("Sopa de lentejas con camote", {"Lenteja": 400, "Camote": 300, "Cebolla de cabeza": 150, "Ajo": 15, "Aceite vegetal": 30}),
    ("Crema de zanahoria con quinua", {"Zanahoria": 500, "Quinua": 150, "Cebolla de cabeza": 100, "Aceite vegetal": 25}),
    ("Sopa de arroz y vainitas", {"Arroz grano blanco": 200, "Vainita": 300, "Cebolla de cabeza": 100, "Ajo": 10, "Aceite vegetal": 25}),
    ("Crema de apio con papa", {"Apio": 300, "Papa blanca": 300, "Cebolla de cabeza": 100, "Aceite vegetal": 25}),
    ("Arroz con pollo criollo", {"Arroz grano blanco": 500, "Pollo eviscerado": 600, "Cebolla de cabeza": 150, "Tomate": 200, "Aji fresco": 30, "Arveja grano verde": 100, "Aceite vegetal": 50}),
    ("Seco de pollo con yuca", {"Pollo eviscerado": 700, "Yuca": 500, "Cebolla de cabeza": 150, "Aji fresco": 40, "Ajo": 20, "Limon": 40, "Aceite vegetal": 50}),
    ("Aji de gallina sin leche", {"Pollo eviscerado": 600, "Pan frances": 200, "Cebolla de cabeza": 150, "Aji fresco": 50, "Ajo": 15, "Papa blanca": 500, "Aceite vegetal": 50}),
    ("Escabeche de pollo", {"Pollo eviscerado": 600, "Cebolla de cabeza": 250, "Aji fresco": 30, "Zanahoria": 200, "Limon": 50, "Aceite vegetal": 40}),
    ("Picante de camote con queso", {"Camote": 600, "Queso fresco": 200, "Aji fresco": 40, "Cebolla de cabeza": 100, "Ajo": 10, "Aceite vegetal": 40}),
    ("Papa a la huancaina con choclo", {"Papa amarilla": 800, "Queso fresco": 200, "Aji fresco": 40, "Choclo": 300, "Limon": 30}),
    ("Causa de palta", {"Papa amarilla": 800, "Palta fuerte": 200, "Limon": 60, "Aji fresco": 20, "Aceite vegetal": 40}),
    ("Papa rellena de arveja", {"Papa amarilla": 800, "Arveja grano verde": 200, "Cebolla de cabeza": 100, "Aji fresco": 20, "Aceite vegetal": 60}),
    ("Chicharron de papa", {"Papa huayro": 900, "Aceite vegetal": 100, "Limon": 40, "Aji fresco": 20}),
    ("Tortilla de queso con tomate", {"Queso fresco": 250, "Tomate": 200, "Cebolla de cabeza": 80, "Aji fresco": 15, "Aceite vegetal": 40}),
    ("Solterito de habas", {"Haba grano verde": 300, "Papa blanca": 300, "Tomate": 200, "Cebolla de cabeza": 100, "Aji fresco": 20, "Queso fresco": 150, "Limon": 40}),
    ("Ensalada de quinua con mango", {"Quinua": 300, "Mango": 400, "Tomate": 150, "Cebolla de cabeza": 80, "Limon": 40}),
    ("Ensalada de lentejas con naranja", {"Lenteja": 300, "Naranja": 300, "Cebolla de cabeza": 80, "Apio": 100, "Aceite vegetal": 30}),
    ("Ensalada de garbanzos con palta", {"Garbanzo": 300, "Palta fuerte": 200, "Tomate": 200, "Limon": 40, "Aceite vegetal": 30}),
    ("Camote marinado con limon y aji", {"Camote": 500, "Limon": 60, "Cebolla de cabeza": 150, "Aji fresco": 30}),
    ("Anticuchos de corazon con papas", {"Pollo eviscerado": 700, "Papa blanca": 600, "Aji fresco": 40, "Ajo": 20, "Limon": 40, "Aceite vegetal": 40}),
    ("Pollo al ajo con arroz", {"Pollo eviscerado": 700, "Arroz grano blanco": 400, "Ajo": 30, "Limon": 40, "Aceite vegetal": 50}),
    ("Pollo en salsa de tomate", {"Pollo eviscerado": 700, "Tomate": 300, "Cebolla de cabeza": 150, "Ajo": 15, "Fideos tallarin": 400, "Aceite vegetal": 50}),
    ("Fricase de pollo con zapallo", {"Pollo eviscerado": 700, "Zapallo macre": 400, "Papa amarilla": 400, "Cebolla de cabeza": 150, "Aji fresco": 30, "Aceite vegetal": 50}),
    ("Pollo guisado con vainitas", {"Pollo eviscerado": 700, "Vainita": 400, "Papa blanca": 400, "Cebolla de cabeza": 150, "Tomate": 200, "Aceite vegetal": 50}),
    ("Papas con ajonjoli y quinua", {"Papa amarilla": 800, "Quinua": 200, "Aji fresco": 25, "Aceite vegetal": 40}),
    ("Yuca con salsa de aji", {"Yuca": 800, "Aji fresco": 40, "Cebolla de cabeza": 100, "Limon": 40, "Aceite vegetal": 40}),
    ("Olluco con queso", {"Olluco": 600, "Queso fresco": 200, "Aji fresco": 30, "Cebolla de cabeza": 100, "Lechuga": 100}),
    ("Locro de zapallo sin leche", {"Zapallo macre": 600, "Papa amarilla": 400, "Camote": 200, "Cebolla de cabeza": 150, "Ajo": 15, "Aceite vegetal": 50}),
    ("Zapallo relleno con garbanzo", {"Zapallo macre": 500, "Garbanzo": 300, "Cebolla de cabeza": 100, "Aji fresco": 25, "Queso fresco": 150}),
    ("Camote glaseado con naranja", {"Camote": 800, "Naranja": 200, "Azucar comercial": 50, "Aceite vegetal": 30}),
    ("Vainitas con tomate", {"Vainita": 500, "Tomate": 250, "Cebolla de cabeza": 100, "Ajo": 15, "Aceite vegetal": 40}),
    ("Menestra de frijol con arroz", {"Frijol grano seco": 400, "Arroz grano blanco": 400, "Cebolla de cabeza": 150, "Ajo": 20, "Aji fresco": 25, "Aceite vegetal": 50}),
    ("Lentejas con arroz y cebolla", {"Lenteja": 400, "Arroz grano blanco": 400, "Cebolla de cabeza": 200, "Tomate": 150, "Aceite vegetal": 50}),
    ("Garbanzos guisados con camote", {"Garbanzo": 400, "Camote": 300, "Cebolla de cabeza": 150, "Tomate": 200, "Aji fresco": 25, "Aceite vegetal": 50}),
    ("Arroz con atun de quinua", {"Quinua": 300, "Arroz grano blanco": 200, "Tomate": 200, "Cebolla de cabeza": 100, "Aji fresco": 20, "Aceite vegetal": 40}),
    ("Tallarines con queso y tomate", {"Fideos tallarin": 400, "Queso fresco": 250, "Tomate": 250, "Ajo": 10, "Aceite vegetal": 40}),
    ("Arroz tapado de garbanzo", {"Arroz grano blanco": 400, "Garbanzo": 300, "Cebolla de cabeza": 100, "Tomate": 150, "Aji fresco": 20, "Aceite vegetal": 40}),
    ("Arroz con aji amarillo y camote", {"Arroz grano blanco": 400, "Camote": 300, "Aji fresco": 40, "Cebolla de cabeza": 100, "Aceite vegetal": 40}),
    ("Fideos con zapallo y aji", {"Fideos tallarin": 400, "Zapallo macre": 300, "Aji fresco": 30, "Cebolla de cabeza": 100, "Aceite vegetal": 40}),
    ("Arroz con apio y cebolla", {"Arroz grano blanco": 400, "Apio": 150, "Cebolla de cabeza": 100, "Ajo": 15, "Aceite vegetal": 40}),
    ("Chaufa de arroz con vainitas", {"Arroz grano blanco": 500, "Vainita": 200, "Cebolla de cabeza": 100, "Aji fresco": 20, "Aceite vegetal": 50}),
    ("Papa al horno con limon", {"Papa huayro": 900, "Limon": 50, "Ajo": 20, "Aceite vegetal": 50}),
    ("Camote con salsa criolla", {"Camote": 700, "Cebolla de cabeza": 200, "Tomate": 200, "Limon": 50, "Aji fresco": 20}),
    ("Zanahoria salteada con ajonjoli", {"Zanahoria": 600, "Quinua": 100, "Ajo": 15, "Aceite vegetal": 40}),
    ("Beterraga a la parrilla", {"Beterraga": 700, "Limon": 40, "Aceite vegetal": 40, "Apio": 100}),
    ("Tomates rellenos de quinua", {"Tomate": 400, "Quinua": 250, "Cebolla de cabeza": 80, "Limon": 30, "Aceite vegetal": 30}),
    ("Papa con ajonjoli y aji", {"Papa blanca": 800, "Quinua": 150, "Aji fresco": 30, "Aceite vegetal": 40}),
    ("Tarta de manzana casera", {"Manzana": 500, "Harina de trigo": 400, "Azucar comercial": 100, "Aceite vegetal": 80}),
    ("Compota de mango", {"Mango": 500, "Azucar comercial": 60, "Limon": 30}),
    ("Ensalada de platano y naranja", {"Platano": 400, "Naranja": 300, "Azucar comercial": 40}),
    ("Mazamorra de quinua", {"Quinua": 300, "Azucar comercial": 100, "Camote": 200}),
    ("Budin de pan sin leche", {"Pan frances": 400, "Azucar comercial": 120, "Manzana": 200, "Aceite vegetal": 30}),
    ("Refresco de camote", {"Camote": 400, "Azucar comercial": 80, "Limon": 40}),
    ("Chicha de manzana", {"Manzana": 500, "Azucar comercial": 80, "Limon": 30}),
    ("Jugo de naranja con pan", {"Naranja": 600, "Pan frances": 350, "Queso fresco": 150}),
    ("Mango con pan", {"Mango": 500, "Pan frances": 300, "Aceite vegetal": 15}),
    ("Tostadas con tomate y aji", {"Pan frances": 350, "Tomate": 250, "Aji fresco": 15, "Aceite vegetal": 25}),
    ("Papa con salsa de camote", {"Papa blanca": 800, "Camote": 300, "Aji fresco": 25, "Limon": 30}),
    ("Arveja con zanahoria", {"Arveja grano verde": 400, "Zanahoria": 300, "Cebolla de cabeza": 100, "Ajo": 15, "Aceite vegetal": 40}),
    ("Haba salteada con ajonjoli", {"Haba grano verde": 500, "Quinua": 100, "Aji fresco": 20, "Aceite vegetal": 40}),
    ("Frijol con camote al ajo", {"Frijol grano seco": 400, "Camote": 300, "Ajo": 25, "Aceite vegetal": 40}),
    ("Choclo con salsa de palta", {"Choclo": 500, "Palta fuerte": 200, "Limon": 40, "Aji fresco": 15}),
    ("Garbanzo con zapallo", {"Garbanzo": 400, "Zapallo macre": 300, "Cebolla de cabeza": 100, "Ajo": 15, "Aceite vegetal": 40}),
    ("Arroz con habas y camote", {"Arroz grano blanco": 400, "Haba grano verde": 300, "Camote": 200, "Aji fresco": 25, "Aceite vegetal": 40}),
    ("Limonada con galletas de avena", {"Limon": 150, "Azucar comercial": 60, "Avena": 150, "Aceite vegetal": 30}),
    ("Quinua de desayuno con limon", {"Quinua": 300, "Limon": 60, "Azucar comercial": 40}),
    ("Avena con mango", {"Avena": 200, "Mango": 300, "Azucar comercial": 40}),
    ("Pollo con quinua y verduras", {"Pollo eviscerado": 700, "Quinua": 300, "Zanahoria": 200, "Vainita": 200, "Cebolla de cabeza": 100, "Aceite vegetal": 50}),
    ("Pollo a la brasa casero con camote", {"Pollo eviscerado": 800, "Camote": 500, "Papa amarilla": 400, "Ajo": 25, "Limon": 50, "Aceite vegetal": 40}),
    ("Cau cau de pollo sin leche", {"Pollo eviscerado": 600, "Papa amarilla": 500, "Palta fuerte": 150, "Aji fresco": 40, "Cebolla de cabeza": 150, "Aceite vegetal": 50}),
    ("Parihuela criolla sin pescado", {"Tomate": 300, "Cebolla de cabeza": 150, "Aji fresco": 40, "Ajo": 20, "Camote": 400, "Aceite vegetal": 40}),
    ("Carapulcra sin papa seca", {"Arroz grano blanco": 300, "Frijol grano seco": 300, "Cebolla de cabeza": 150, "Aji fresco": 40, "Ajo": 20, "Camote": 300, "Aceite vegetal": 50}),
    ("Patasca vegetariana", {"Arroz grano blanco": 250, "Frijol grano seco": 300, "Papa blanca": 400, "Cebolla de cabeza": 150, "Aji fresco": 30, "Ajo": 15}),
    ("Picante de queso con papas", {"Papa amarilla": 800, "Queso fresco": 250, "Aji fresco": 50, "Cebolla de cabeza": 150, "Ajo": 15, "Aceite vegetal": 50}),
    ("Papa seca con aji", {"Papa huayro": 800, "Aji fresco": 40, "Cebolla de cabeza": 150, "Ajo": 20, "Aceite vegetal": 50}),
    ("Zapallo frito con azucar", {"Zapallo macre": 500, "Azucar comercial": 80, "Aceite vegetal": 60}),
    ("Ensalada criolla de lechuga", {"Lechuga": 300, "Tomate": 250, "Cebolla de cabeza": 150, "Limon": 50, "Aceite vegetal": 30}),
    ("Ensalada de zanahoria y manzana", {"Zanahoria": 300, "Manzana": 300, "Limon": 40, "Azucar comercial": 20}),
    ("Vainitas con garbanzo", {"Vainita": 400, "Garbanzo": 300, "Tomate": 200, "Cebolla de cabeza": 100, "Aceite vegetal": 40}),
    ("Arroz con palta", {"Arroz grano blanco": 400, "Palta fuerte": 250, "Limon": 40, "Cebolla de cabeza": 100, "Aceite vegetal": 30}),
    ("Fideos frios con mango", {"Fideos tallarin": 400, "Mango": 300, "Cebolla de cabeza": 80, "Limon": 40, "Aceite vegetal": 30}),
]


def main() -> None:
    datos = json.loads(RECETARIO.read_text(encoding="utf-8"))
    recetas = datos if isinstance(datos, list) else datos["recetas"]
    existentes = {r["nombre"] for r in recetas}
    agregadas = 0
    for nombre, ingredientes in NUEVAS:
        if nombre in existentes:
            continue
        limpios = {k: v for k, v in ingredientes.items() if v > 0}
        recetas.append({"nombre": nombre, "ingredientes": limpios})
        agregadas += 1
    if isinstance(datos, list):
        salida = recetas
    else:
        datos["recetas"] = recetas
        salida = datos
    RECETARIO.write_text(
        json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"recetas agregadas: {agregadas} | total: {len(recetas)}")


if __name__ == "__main__":
    main()
