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

    FUENTE_ENERGIA = ("Informe Tecnico Requerimiento de energia y nutrientes "
                      "para la poblacion peruana, CENAN-INS 2013/2015")
    REQUERIMIENTOS = {
        "adulto_varon_30_59": {
            "kcal": 2416.0, "proteina": 49.55, "grasa": 67.11,
            "carbohidrato": 332.20, "hierro": 13.7, "calcio": 1000.0,
            "vitamina_a": 900.0, "vitamina_c": 90.0,
        },
        "adulto_mujer_30_49": {
            "kcal": 1950.0, "proteina": 42.16, "grasa": 54.17,
            "carbohidrato": 268.13, "hierro": 19.6, "calcio": 1000.0,
            "vitamina_a": 700.0, "vitamina_c": 75.0,
        },
        "nino_varon_7": {
            "kcal": 1518.0, "proteina": 22.99, "grasa": 42.17,
            "carbohidrato": 208.73, "hierro": 8.9, "calcio": 800.0,
            "vitamina_a": 400.0, "vitamina_c": 25.0,
        },
        "nina_mujer_5": {
            "kcal": 1262.0, "proteina": 18.15, "grasa": 35.06,
            "carbohidrato": 173.53, "hierro": 6.3, "calcio": 800.0,
            "vitamina_a": 400.0, "vitamina_c": 25.0,
        },
    }
    FUENTES_POR_NUTRIENTE = {
        "kcal": FUENTE_ENERGIA + ", urbano, actividad fisica ligera",
        "proteina": ("FAO/WHO/UNU 2007 nivel seguro: 0.83 g/kg/d adultos "
                     "(pesos de referencia 59.7/50.8 kg) y 0.95 g/kg/d ninos "
                     "(24.2/19.1 kg)"),
        "grasa": ("25% de la energia total (rango Minsa 20-35%); "
                  "estado propuesto, pendiente de validacion nutricional"),
        "carbohidrato": ("55% de la energia total (rango Minsa 45-65%); "
                         "estado propuesto, pendiente de validacion nutricional"),
        "hierro": FUENTE_ENERGIA + ", biodisponibilidad dietetica moderada 10%",
        "calcio": FUENTE_ENERGIA + ", mg/dia",
        "vitamina_a": FUENTE_ENERGIA + ", ug/dia",
        "vitamina_c": FUENTE_ENERGIA + ", mg/dia",
    }
    cursor.execute("DELETE FROM dbo.requerimiento_diario")
    for grupo, valores in REQUERIMIENTOS.items():
        for nutriente in NUTRIENTES:
            cursor.execute(
                "INSERT INTO dbo.requerimiento_diario "
                "(grupo_etario, nutriente, cantidad_diaria, unidad, fuente) "
                "VALUES (?, ?, ?, ?, ?)",
                grupo, nutriente, valores[nutriente],
                "g/dia" if nutriente != "kcal" else "kcal/dia",
                FUENTES_POR_NUTRIENTE[nutriente],
            )
    cn.commit()
    cursor.execute("SELECT COUNT(*) FROM dbo.requerimiento_diario")
    print(f"requerimientos insertados: {cursor.fetchone()[0]}")

    cursor.execute("SELECT COUNT(*), COUNT(DISTINCT producto_id) FROM dbo.nutriente_alimento")
    total, alimentos = cursor.fetchone()
    print(f"insertados: {inserciones} filas | productos: {alimentos} | nulos: {len(nulos)}")
    for fila in nulos:
        print("  valor ausente en CENAN:", fila)
    cn.close()


if __name__ == "__main__":
    main()
