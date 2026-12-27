import os

NOMBRES_TIENDAS = ("plazavea", "wong", "metro", "vivanda")


def requerir_variable(nombre: str) -> str:
    valor = os.getenv(nombre, "").strip()
    if not valor:
        raise RuntimeError(
            f"Variable de entorno requerida no definida: {nombre}")
    return valor


def tiendas_url(nombres: list) -> dict:
    return {
        nombre: requerir_variable(f"INGESTA_URL_{nombre.upper()}")
        for nombre in nombres
    }

TERMINOS = {
    "Arroz grano blanco": "arroz",
    "Fideos tallarin": "fideos",
    "Harina de trigo": "harina",
    "Quinua": "quinua",
    "Avena": "avena",
    "Pan frances": "pan frances",
    "Papa blanca": "papa blanca",
    "Papa amarilla": "papa amarilla",
    "Papa huayro": "papa huayro",
    "Camote": "camote",
    "Yuca": "yuca",
    "Olluco": "olluco",
    "Cebolla de cabeza": "cebolla",
    "Tomate": "tomate",
    "Zanahoria": "zanahoria",
    "Lechuga": "lechuga",
    "Zapallo macre": "zapallo",
    "Vainita": "vainita",
    "Aji fresco": "aji fresco",
    "Ajo": "ajo",
    "Beterraga": "beterraga",
    "Choclo": "choclo",
    "Limon": "limon",
    "Apio": "apio",
    "Espinaca": "espinaca",
    "Platano": "platano",
    "Manzana": "manzana",
    "Naranja": "naranja",
    "Palta fuerte": "palta",
    "Mango": "mango",
    "Pollo eviscerado": "pollo",
    "Pescado bonito": "bonito",
    "Huevos": "huevos",
    "Leche evaporada": "leche evaporada",
    "Queso fresco": "queso fresco",
    "Frijol grano seco": "frijol",
    "Lenteja": "lenteja",
    "Garbanzo": "garbanzo",
    "Arveja grano verde": "arveja",
    "Haba grano verde": "haba",
    "Aceite vegetal": "aceite",
    "Azucar comercial": "azucar",
    "Cafe": "cafe",
}

FALLBACKS = {
    "Papa blanca": "papa",
    "Papa amarilla": "papa",
    "Papa huayro": "papa huayro",
    "Leche evaporada": "leche",
    "Queso fresco": "queso",
    "Pan frances": "pan",
    "Aji fresco": "aji",
    "Pollo eviscerado": "pollo entero",
    "Haba grano verde": "haba",
    "Cebolla de cabeza": "cebolla roja",
    "Cafe": "cafe molido",
}

PRODUCTO_CLASE = {
    "Arroz grano blanco": ["DESPENSA"],
    "Fideos tallarin": ["DESPENSA"],
    "Harina de trigo": ["DESPENSA"],
    "Quinua": ["DESPENSA"],
    "Avena": ["DESPENSA"],
    "Pan frances": ["PANADERIA"],
    "Papa blanca": ["FRESCOS"],
    "Papa amarilla": ["FRESCOS"],
    "Papa huayro": ["FRESCOS"],
    "Camote": ["FRESCOS"],
    "Yuca": ["FRESCOS"],
    "Olluco": ["FRESCOS"],
    "Cebolla de cabeza": ["FRESCOS"],
    "Tomate": ["FRESCOS"],
    "Zanahoria": ["FRESCOS"],
    "Lechuga": ["FRESCOS"],
    "Zapallo macre": ["FRESCOS"],
    "Vainita": ["FRESCOS"],
    "Aji fresco": ["FRESCOS"],
    "Ajo": ["FRESCOS"],
    "Beterraga": ["FRESCOS"],
    "Choclo": ["FRESCOS"],
    "Limon": ["FRESCOS"],
    "Apio": ["FRESCOS"],
    "Espinaca": ["FRESCOS"],
    "Platano": ["FRESCOS"],
    "Manzana": ["FRESCOS"],
    "Naranja": ["FRESCOS"],
    "Palta fuerte": ["FRESCOS"],
    "Mango": ["FRESCOS"],
    "Pollo eviscerado": ["CARNES"],
    "Pescado bonito": ["CARNES"],
    "Huevos": ["LACTEOS"],
    "Leche evaporada": ["DESPENSA", "LACTEOS"],
    "Queso fresco": ["LACTEOS"],
    "Frijol grano seco": ["DESPENSA"],
    "Lenteja": ["DESPENSA"],
    "Garbanzo": ["DESPENSA"],
    "Arveja grano verde": ["FRESCOS", "DESPENSA"],
    "Haba grano verde": ["FRESCOS", "DESPENSA"],
    "Aceite vegetal": ["DESPENSA"],
    "Azucar comercial": ["DESPENSA"],
    "Cafe": ["DESPENSA"],
}

CLASE_CATEGORIAS = {
    "FRESCOS": ["frutas", "verduras", "hortalizas", "frescos"],
    "DESPENSA": ["abarrotes", "despensa", "market", "alimentos", "envasados", "aceites", "desayuno", "cereales"],
    "LACTEOS": ["lacteos", "quesos", "huevos", "refrigerados", "frescos"],
    "CARNES": ["carnes", "polleria", "pescados", "aves", "frescos"],
    "PANADERIA": ["panaderia", "panificados", "frescos"],
}
