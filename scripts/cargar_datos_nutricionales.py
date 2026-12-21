import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.db import conectar

COMPOSICION = json.load(open(RAIZ / "docs" / "cenan_composicion.json", encoding="utf-8"))
FUENTE_BASE = "Tablas Peruanas de Composicion de Alimentos, CENAN-INS, 10ma ed. 2017"
NUTRIENTES = ("kcal", "proteina", "grasa", "carbohidrato",
              "hierro", "calcio", "vitamina_a", "vitamina_c")

MAPEO = {
    "Arroz grano blanco": ("A 3", ""),
    "Fideos tallarin": ("A 22", ""),
    "Harina de trigo": ("A 63", ""),
    "Quinua": ("A 54", ""),
    "Avena": ("A 5", ""),
    "Pan frances": ("A 49", ""),
    "Papa blanca": ("U 19", ""),
    "Papa amarilla": ("U 18", ""),
    "Papa huayro": ("U 23", ""),
    "Camote": ("U 3", ""),
    "Yuca": ("U 36", ""),
    "Olluco": ("U 17", ""),
    "Cebolla de cabeza": ("B 29", ""),
    "Tomate": ("B 80", ""),
    "Zanahoria": ("B 85", ""),
    "Lechuga": ("B 53", ""),
    "Zapallo macre": ("B 89", ""),
    "Vainita": ("B 84", ""),
    "Aji fresco": ("B 3", ""),
    "Ajo": ("B 13", ""),
    "Beterraga": ("U 31", ""),
    "Choclo": ("A 34", ""),
    "Apio": ("B 17", ""),
    "Espinaca": ("B 108", ""),
    "Limon": ("C 34", "; forma de consumo: jugo"),
    "Platano": ("C 71", ""),
    "Manzana": ("C 42", ""),
    "Naranja": ("C 48", ""),
    "Palta fuerte": ("C 131", ""),
    "Mango": ("C 41", ""),
    "Pollo eviscerado": ("F 26", "; carne pulpa, equivalencia por 100 g comestible"),
    "Pescado bonito": ("E 27", ""),
    "Huevos": ("J 4", ""),
    "Leche evaporada": ("G 7", ""),
    "Queso fresco": ("G 14", ""),
    "Frijol grano seco": ("T 15", ""),
    "Lenteja": ("T 52", ""),
    "Garbanzo": ("T 44", ""),
    "Arveja grano verde": ("T 2", ""),
    "Haba grano verde": ("T 47", ""),
    "Aceite vegetal": ("D 4", ""),
    "Azucar comercial": ("K 1", ""),
    "Cafe": ("H 16", "; forma de consumo: infusion"),
}


def main() -> None:
    cn = conectar()
    cursor = cn.cursor()
    cursor.execute("SELECT producto_id, nombre_canonico FROM dbo.producto")
    productos = {nombre: pid for pid, nombre in cursor.fetchall()}

    faltantes_mapeo = [n for n in MAPEO if n not in productos]
    if faltantes_mapeo:
        raise SystemExit(f"alimentos del mapeo sin producto en DB: {faltantes_mapeo}")

    cursor.execute("DELETE FROM dbo.nutriente_alimento")
    inserciones = 0
    nulos = []
    for nombre, (codigo, nota) in MAPEO.items():
        entrada = COMPOSICION.get(codigo)
        if entrada is None:
            raise SystemExit(f"codigo CENAN ausente en la extraccion: {codigo}")
        fuente = f"{FUENTE_BASE}, codigo {codigo}{nota}"
        for nutriente in NUTRIENTES:
            valor = entrada.get(nutriente)
            if valor is None:
                nulos.append((nombre, nutriente))
            cursor.execute(
                "INSERT INTO dbo.nutriente_alimento "
                "(producto_id, nutriente, valor_por_100g, fuente) "
                "VALUES (?, ?, ?, ?)",
                productos[nombre], nutriente, valor, fuente,
            )
            inserciones += 1
    cn.commit()

    cursor.execute("SELECT COUNT(*), COUNT(DISTINCT producto_id) FROM dbo.nutriente_alimento")
    total, alimentos = cursor.fetchone()
    print(f"insertados: {inserciones} filas | productos: {alimentos} | nulos: {len(nulos)}")
    for fila in nulos:
        print("  valor ausente en CENAN:", fila)
    cn.close()


if __name__ == "__main__":
    main()
