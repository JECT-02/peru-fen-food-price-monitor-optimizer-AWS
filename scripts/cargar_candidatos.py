import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db import conectar
from cargar_datos_nutricionales import COMPOSICION, FUENTE_BASE, NUTRIENTES

GRUPO = "Tuberculos y raices"

CANDIDATOS = {
    "Papa canchan": ("U 53", GRUPO, "papa canchan"),
    "Arracacha": ("U 1", GRUPO, "arracacha"),
    "Kiwicha": ("A 1", "Cereales y derivados", "kiwicha"),
    "Pan de molde": ("A 47", "Cereales y derivados", "pan de molde"),
    "Frejol castilla": ("T 20", "Legumbres", "frijol castilla"),
    "Frejol negro": ("T 26", "Legumbres", "frijol negro"),
    "Frejol california": ("T 14", "Legumbres", "frijol california"),
    "Tarhui": ("T 39", "Legumbres", "tarhui o chocho"),
    "Pavo": ("F 25", "Carnes y pescados", "pavo"),
    "Res": ("F 35", "Carnes y pescados", "carne de res"),
    "Cerdo": ("F 13", "Carnes y pescados", "carne de cerdo"),
    "Higado de pollo": ("F 28", "Carnes y pescados", "higado de pollo"),
    "Leche en polvo": ("G 5", "Lacteos y huevos", "leche en polvo"),
    "Leche fresca": ("G 9", "Lacteos y huevos", "leche fresca"),
    "Platano de isla": ("C 70", "Frutas", "platano de isla"),
    "Melon": ("C 45", "Frutas", "melon"),
    "Pina": ("C 69", "Frutas", "pina"),
    "Mandarina": ("C 40", "Frutas", "mandarina"),
    "Papaya": ("C 59", "Frutas", "papaya"),
    "Sandia": ("C 83", "Frutas", "sandia"),
    "Guayaba": ("C 23", "Frutas", "guayaba"),
    "Brocoli": ("B 21", "Hortalizas", "brocoli"),
    "Col": ("B 31", "Hortalizas", "col blanca"),
    "Acelga": ("B 1", "Hortalizas", "acelga"),
    "Coliflor": ("B 38", "Hortalizas", "coliflor"),
    "Pepino": ("C 61", "Hortalizas", "pepino"),
    "Aceite de girasol": ("D 4", "Aceites y otros", "aceite de girasol"),
    "Aceite de maiz": ("D 5", "Aceites y otros", "aceite de maiz"),
    "Azucar rubia": ("K 2", "Azucares", "azucar rubia"),
}

def main() -> None:
    cn = conectar()
    cursor = cn.cursor()
    cursor.execute("SELECT producto_id, nombre_canonico FROM dbo.producto")
    productos = {nombre: pid for pid, nombre in cursor.fetchall()}

    nuevos = 0
    actualizados = 0
    excluidos = []
    for nombre, (codigo, grupo, termino) in CANDIDATOS.items():
        entrada = COMPOSICION.get(codigo)
        if entrada is None:
            raise SystemExit(f"codigo CENAN ausente: {codigo}")
        incompleto = [n for n in NUTRIENTES if entrada.get(n) is None]
        if incompleto:
            excluidos.append((nombre, codigo, incompleto))
            continue
        if nombre in productos:
            producto_id = productos[nombre]
            actualizados += 1
        else:
            cursor.execute(
                "INSERT INTO dbo.producto (nombre_canonico, grupo, "
                "fuentes) OUTPUT INSERTED.producto_id VALUES (?, ?, ?)",
                nombre, grupo, "CENAN-INS; VTEX (por agregar)")
            producto_id = cursor.fetchval()
            nuevos += 1
        fuente = f"{FUENTE_BASE}, codigo {codigo}"
        for nutriente in NUTRIENTES:
            cursor.execute(
                "SELECT 1 FROM dbo.nutriente_alimento "
                "WHERE producto_id = ? AND nutriente = ?",
                producto_id, nutriente)
            existe = cursor.fetchone()
            if existe:
                cursor.execute(
                    "UPDATE dbo.nutriente_alimento SET valor_por_100g = ?, "
                    "fuente = ? WHERE producto_id = ? AND nutriente = ?",
                    float(entrada[nutriente]), fuente, producto_id,
                    nutriente)
            else:
                cursor.execute(
                    "INSERT INTO dbo.nutriente_alimento "
                    "(producto_id, nutriente, valor_por_100g, fuente) "
                    "VALUES (?, ?, ?, ?)",
                    producto_id, nutriente, float(entrada[nutriente]),
                    fuente)
        cursor.execute(
            "SELECT 1 FROM dbo.limite_porcion WHERE producto_id = ?",
            producto_id)
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO dbo.limite_porcion (producto_id, "
                "porcion_minima_g, porcion_maxima_g, estado) "
                "VALUES (?, 50, 3500, 'propuesto')",
                producto_id)
    cn.commit()
    for nombre, codigo, incompleto in excluidos:
        print(f"excluido (CENAN GAP {codigo}): {nombre} sin {incompleto}")
    cursor.execute(
        "SELECT COUNT(*) FROM dbo.producto")
    total = cursor.fetchone()[0]
    print(f"productos nuevos: {nuevos} | actualizados: {actualizados} | "
          f"excluidos por CENAN GAP: {len(excluidos)} | total en DB: {total}")


if __name__ == "__main__":
    main()
