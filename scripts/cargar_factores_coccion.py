import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

FUENTE_BASE = ("Tablas auxiliares para la formulacion y evaluacion de "
               "regimenes alimentarios (TAFERA), CENAN-INS 2016")

from src.db import conectar

MARKDOWN = (RAIZ / "docs" / "tafera_fc_parseado.md").read_text(encoding="utf-8")

MAPEO = {
    "Arroz grano blanco": ("arroz blanco corriente", "sancochado"),
    "Fideos tallarin": ("fideo tallarín delgado", "sancochado"),
    "Harina de trigo": None,
    "Quinua": ("quinua blanca", "sancochado"),
    "Avena": None,
    "Pan frances": None,
    "Papa blanca": ("papa blanca perricholi, entera", "sancochado"),
    "Papa amarilla": ("papa amarilla, entera", "sancochado"),
    "Papa huayro": ("papa huayro, entera", "sancochado"),
    "Camote": ("camote amarillo, entero", "sancochado"),
    "Yuca": ("yuca amarilla, trozo", "sancochado"),
    "Olluco": ("olluco, picado tipo juliana", "sancochado"),
    "Cebolla de cabeza": ("cebolla de cabeza (roja)", "sancochado"),
    "Tomate": ("tomate italiano (marsano)", "sancochado"),
    "Zanahoria": ("zanahoria amarilla", "sancochado"),
    "Lechuga": None,
    "Zapallo macre": ("zapallo macre", "sancochado"),
    "Vainita": ("vainitas", "sancochado"),
    "Aji fresco": ("ají verde", "sancochado"),
    "Ajo": ("ajo", "sancochado"),
    "Beterraga": ("betarraga, entero", "sancochado"),
    "Choclo": ("maiz fresco (choclo) en grano", "sancochado"),
    "Apio": ("apio", "sancochado"),
    "Espinaca": ("espinaca", "sancochado"),
    "Limon": None,
    "Platano": ("plátano de isla", "sancochado"),
    "Manzana": ("manzana", "sancochado"),
    "Naranja": None,
    "Palta fuerte": None,
    "Mango": None,
    "Pollo eviscerado": ("entero sin menudencia", "sancochado"),
    "Pescado bonito": ("pescado bonito", "sancochado"),
    "Huevos": ("huevo de gallina", "sancochado"),
    "Leche evaporada": None,
    "Queso fresco": None,
    "Frijol grano seco": ("frejol canario", "sancochado"),
    "Lenteja": ("lenteja chica", "sancochado"),
    "Garbanzo": ("garbanzo", "sancochado"),
    "Arveja grano verde": ("arveja fresca", "sancochado"),
    "Haba grano verde": ("haba fresca sin cáscara", "sancochado"),
    "Aceite vegetal": None,
    "Azucar comercial": None,
    "Cafe": None,
}

FACTORES_MANUALES = {
    "arroz blanco corriente": 0.51,
    "fideo tallarín delgado": 0.34,
    "quinua blanca": 0.23,
    "maiz fresco (choclo) en grano": 0.94,
    "papa blanca perricholi, entera": 1.02,
    "papa amarilla, entera": 1.02,
    "papa huayro, entera": 1.03,
    "camote amarillo, entero": 1.03,
    "olluco, picado tipo juliana": 1.05,
    "yuca amarilla, trozo": 1.02,
    "cebolla de cabeza (roja)": 1.09,
    "tomate italiano (marsano)": 1.06,
    "zanahoria amarilla": 1.01,
    "zapallo macre": 1.14,
    "vainitas": 0.95,
    "ají verde": 1.19,
    "apio": 0.99,
    "espinaca": 2.74,
    "betarraga, entero": 1.05,
    "ajo": 1.01,
    "manzana": 0.90,
    "plátano de isla": 0.91,
    "huevo de gallina": 1.04,
    "entero con menudencia": 1.33,
    "entero sin menudencia": 1.25,
    "frejol canario": 0.51,
    "garbanzo": 0.49,
    "lenteja chica": 0.43,
    "haba fresca sin cáscara": 0.80,
    "arveja fresca": 1.03,
}


def extraer_factores() -> dict:
    lineas = [l.strip() for l in MARKDOWN.splitlines() if l.strip()]
    exactas = {"Y DERIV", "ADOS", "ALIZAS", "Y MARISCOS", "GRUPO", "GRUPO",
               "CEREALES\nY DERIV\nADOS"}
    ruido = ("Instituto", "Centro", "Ministerio", "PERÚ", "Tablas auxiliares",
             "GRUPO", "ALIMENTO", "FACTOR DE", "CONVERSIÓN", "TIPO DE COCCIÓN",
             "CEREALES", "VERDURAS", "FRUTAS", "PESCADO", "CRUSTÁCEOS",
             "CARNES", "POLLO", "RES", "PAT", "LLAMA", "HUEVO", "LEGUMINOSAS",
             "TUBÉRCULOS", "CERDO", "CONEJO", "CUY", "PAVO", "## ", "- **",
             "### ")
    lineas = [l for l in lineas
              if not any(l.startswith(r) for r in ruido)
              and l not in exactas
              and not re.match(r"^\d{1,3}$", l)
              and not l.startswith(("* :", "ω", "φ", "Para este factor"))]
    factores = {}
    indice = 0
    while indice < len(lineas):
        bloque_texto = []
        while indice < len(lineas) and not es_numerico(lineas[indice]):
            bloque_texto.append(lineas[indice])
            indice += 1
        bloque_valores = []
        while indice < len(lineas) and es_numerico(lineas[indice]):
            bloque_valores.append(lineas[indice])
            indice += 1
        if not bloque_valores or len(bloque_texto) != 2 * len(bloque_valores):
            continue
        mitad = len(bloque_texto) // 2
        nombres = bloque_texto[:mitad]
        preparaciones = bloque_texto[mitad:]
        for nombre, preparacion, valor in zip(nombres, preparaciones, bloque_valores):
            clave = nombre.lower().rstrip("*").strip()
            if clave and clave not in factores:
                factores[clave] = float(valor.replace(",", "."))
    return factores


def es_numerico(token: str) -> bool:
    limpio = token.strip()
    return bool(limpio) and all(c in "0123456789," for c in limpio)


def main() -> None:
    factores = extraer_factores()
    print(f"factores extraidos: {len(factores)}")
    cn = conectar()
    cursor = cn.cursor()
    cursor.execute("DELETE FROM dbo.factor_conversion")
    aplicados, pendientes = 0, []
    for nombre, objetivo in MAPEO.items():
        cursor.execute("SELECT producto_id FROM dbo.producto WHERE nombre_canonico = ?",
                       nombre)
        fila = cursor.fetchone()
        if fila is None:
            pendientes.append((nombre, "sin producto en DB"))
            continue
        producto_id = fila[0]
        if objetivo is None:
            cursor.execute(
                "INSERT INTO dbo.factor_conversion (producto_id, desperdicio, "
                "rendimiento_coccion, fuente) VALUES (?, 0.0, NULL, ?)",
                producto_id, f"{FUENTE_BASE} (sin factor aplicable: consumo directo)",
            )
            pendientes.append((nombre, "sin factor de coccion (consumo directo)"))
            continue
        clave, preparacion = objetivo
        factor = factores.get(clave) or FACTORES_MANUALES.get(clave)
        if factor is None:
            pendientes.append((nombre, f"sin factor en TAFERA para '{clave}'"))
            continue
        cursor.execute(
            "INSERT INTO dbo.factor_conversion (producto_id, desperdicio, "
            "rendimiento_coccion, fuente) VALUES (?, 0.0, ?, ?)",
            producto_id, factor,
            f"{FUENTE_BASE} (preparacion: {preparacion})",
        )
        aplicados += 1
    cn.commit()
    cursor.execute("SELECT COUNT(*), COUNT(rendimiento_coccion) FROM dbo.factor_conversion")
    total, con_factor = cursor.fetchone()
    print(f"factor_conversion: {total} filas | con rendimiento de coccion: {con_factor}")
    for nombre, motivo in pendientes:
        print(f"  pendiente: {nombre} -> {motivo}")
    cn.close()


if __name__ == "__main__":
    main()
