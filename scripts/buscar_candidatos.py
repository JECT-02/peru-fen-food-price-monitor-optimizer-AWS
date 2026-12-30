import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

datos = json.load(open("docs/cenan_composicion.json", encoding="utf-8"))
candidatos = {
    "Arroz grano blanco": "Arroz blanco",
    "Fideos tallarin": "Fideos",
    "Harina de trigo": "Harina de trigo",
    "Quinua": "Quinua",
    "Avena": "Avena envasada",
    "Pan frances": "Pan",
    "Papa blanca": "Papa blanca",
    "Papa amarilla": "Papa amarilla",
    "Papa huayro": "Papa huayro",
    "Camote": "Camote",
    "Yuca": "Yuca",
    "Olluco": "Olluco",
    "Cebolla de cabeza": "Cebolla de cabeza",
    "Tomate": "Tomate italiano",
    "Zanahoria": "Zanahoria",
    "Lechuga": "Lechuga",
    "Zapallo macre": "Zapallo macre",
    "Vainita": "Vainita",
    "Aji fresco": "Aj",
    "Ajo": "Ajo",
    "Beterraga": "Beterraga",
    "Choclo": "Choclo",
    "Apio": "Apio",
    "Espinaca": "Espinaca",
    "Limon": "Lim",
    "Platano": "Pl",
    "Manzana": "Manzana",
    "Naranja": "Naranja",
    "Palta": "Palta",
    "Mango": "Mango",
    "Pollo entero": "Pollo, carne",
    "Pechuga de pollo": "Gallina, pechuga",
    "Pechuga de pavo": "Pavo, pechuga",
    "Pescado bonito": "Pescado bonito",
    "Huevos": "Huevo de gallina entero",
    "Leche evaporada": "Leche evaporada",
    "Queso fresco": "Queso fresco de vaca",
    "Frijol": "Frijol",
    "Lentejas": "Lentejas",
    "Garbanzo": "Garbanzo",
    "Arveja": "Arveja",
    "Haba": "Haba",
    "Aceite": "Aceite vegetal de girasol",
    "Azucar": "Az",
    "Cafe": "Caf",
}

for canonico, patron in candidatos.items():
    patron_l = patron.lower()
    coincidencias = [
        (k, v["nombre"], v.get("kcal"))
        for k, v in datos.items()
        if patron_l in v.get("nombre", "").lower()
    ]
    muestra = coincidencias[:5] if coincidencias else "SIN COINCIDENCIA"
    print(f"{canonico}: {len(coincidencias)} -> {muestra}")
