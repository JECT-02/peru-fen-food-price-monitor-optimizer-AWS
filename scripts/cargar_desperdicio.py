import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FUENTE_BASE = ("Tablas auxiliares para la formulacion y evaluacion de "
               "regimenes alimentarios (TAFERA), CENAN-INS 2016, "
               "tabla de unidades de consumo")

DECISIONES = {
    "Arroz grano blanco": ("1-10", 100.0, None),
    "Fideos tallarin": ("1-60", 100.0, None),
    "Harina de trigo": ("1-170", 100.0, None),
    "Quinua": ("1-146", 100.0, None),
    "Pan frances": ("1-128", 100.0, None),
    "Papa blanca": ("12-53", 89.0, "unidad entera con cascara"),
    "Papa amarilla": ("12-46", 87.0, "unidad entera con cascara"),
    "Papa huayro": ("12-62", 87.0, "unidad grande con cascara"),
    "Camote": ("12-10", 88.0, "unidad grande con cascara"),
    "Yuca": ("12-76", 87.0, "unidad entera con cascara"),
    "Olluco": ("12-39", 98.0, "unidad entera"),
    "Cebolla de cabeza": ("2-38", 98.0, "unidad entera"),
    "Tomate": ("2-69", 99.0, "tomate italiano (Marzano), unidad mediana"),
    "Zanahoria": ("2-83", 90.0, "unidad entera"),
    "Zapallo macre": ("2-93", 86.0, "unidad entera"),
    "Vainita": ("2-75", 95.0, "vainitas enteras"),
    "Aji fresco": ("2-3", 79.0,
                   "fila Ají amarillo, unidad mediana; el ají verde no tiene "
                   "unidad propia en la tabla de unidades de consumo"),
    "Ajo": ("2-17", 91.0, "cabeza entera"),
    "Apio": ("2-26", 75.0, "unidad entera"),
    "Espinaca": ("2-55", 97.0, "atado, hojas"),
    "Beterraga": ("12-4", 84.0, "unidad entera con cascara"),
    "Choclo": ("1-101", 100.0, "grano desgranado"),
    "Limon": ("3-51", 48.0, "unidad mediana con cascara"),
    "Platano": ("3-147", 61.0,
                "unidad mediana con cascara; las variantes de platano no se "
                "distinguen en la tabla, se toma el valor con mas cascara"),
    "Manzana": ("3-71", 95.0, "unidad entera con cascara"),
    "Naranja": ("3-109", 38.0, "unidad pequena con cascara"),
    "Palta fuerte": ("3-123", 81.0, "unidad grande con cascara y pepita"),
    "Mango": ("3-66", 85.0, "unidad mediana"),
    "Pollo entero": ("6-108", 66.0, "fila Pollo (entero con hueso)"),
    "Pechuga de pollo": ("6-96", 100.0, "fila Pollo, filete de"),
    "Pechuga de pavo": (None, 0.0,
                        "sin dato: no hay fila de desperdicio para pechuga de pavo en TAFERA"),
    "Huevos": ("8-3", 88.0, "huevo de gallina, unidad mediana con cascaron"),
    "Frijol grano seco": ("11-34", 100.0, "grano seco"),
    "Lenteja": ("11-111", 100.0, "grano seco"),
    "Garbanzo": ("11-78", 100.0, "grano seco"),
    "Arveja grano verde": ("11-4", 100.0, "grano verde desgranado"),
    "Haba grano verde": ("11-89", 100.0, "grano sin cascara"),
    "Leche evaporada": ("7-2", 100.0, "leche liquida"),
    "Queso fresco": ("7-22", 100.0, "queso fresco de vaca, tajada"),
    "Aceite vegetal": ("4-4", 100.0, "aceite liquido"),
    "Azucar comercial": ("9-8", 100.0, "azucar"),
    "Cafe": (None, 0.0,
             "sin dato: el cafe no tiene unidades de consumo en la tabla "
             "de unidades de TAFERA"),
    "Avena": (None, 0.0,
              "sin dato: la avena no tiene unidades de consumo en la tabla "
              "de unidades de TAFERA"),
    "Lechuga": (None, 0.0,
                "sin dato: la lechuga no aparece en la tabla de unidades "
                "de consumo de TAFERA"),
    "Pescado bonito": (None, 0.0,
                       "sin dato: el bonito no aparece en la tabla de "
                       "unidades de consumo de TAFERA (pendiente ya "
                       "documentado en factores de coccion)"),
}


def cargar_indice() -> dict:
    datos = json.loads((Path(__file__).resolve().parents[1] / "docs" /
                        "tafera_parte_comestible.json").read_text(
                            encoding="utf-8"))
    return {a["codigo"]: a for a in datos}


def validar_decisiones(indice: dict) -> None:
    for nombre, (codigo, pct, _) in DECISIONES.items():
        if codigo is None:
            continue
        fila = indice.get(codigo)
        if fila is None:
            raise SystemExit(f"{nombre}: codigo {codigo} no existe en la "
                             "extraccion")
        pct_extraido = fila["parte_comestible_pct"]
        if pct_extraido is None or abs(float(pct_extraido) - pct) > 0.01:
            raise SystemExit(f"{nombre}: codigo {codigo} tiene "
                             f"{pct_extraido} y la decision usa {pct}")


if __name__ == "__main__":
    validar_decisiones(cargar_indice())
