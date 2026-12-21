import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

from src.db import conectar
from src.solver import NUTRIENTES, resolver

GRUPOS = {
    "Cereales y derivados": "cereal",
    "Tuberculos y raices": "tuberculo",
    "Hortalizas": "verdura",
    "Frutas": "fruta",
    "Carnes y pescados": "proteina",
    "Lacteos y huevos": "proteina",
    "Legumbres": "proteina",
    "Aceites y otros": "otro",
}
GRUPOS_PROTEINA = ("Carnes y pescados", "Lacteos y huevos", "Legumbres")
GRUPOS_VERDURA = ("Hortalizas",)
M_POR_DEFECTO = 50.0
M_POR_DEFECTO = 3500.0
REQUERIMIENTOS_TEMPORALES = {
    "kcal": 14000, "proteina": 350, "grasa": 490, "carbohidrato": 2044,
    "hierro": 84, "calcio": 7000, "vitamina_a": 4200, "vitamina_c": 630,
}


def cargar_alimentos(cn) -> list:
    cursor = cn.cursor()
    cursor.execute(
        "SELECT p.producto_id, p.nombre_canonico, p.grupo, n.nutriente, n.valor_por_100g "
        "FROM dbo.producto p "
        "JOIN dbo.nutriente_alimento n ON n.producto_id = p.producto_id"
    )
    nutrientes = {}
    for pid, nombre, grupo, nutriente, valor in cursor.fetchall():
        entrada = nutrientes.setdefault(pid, {
            "id": pid, "nombre": nombre, "grupo": grupo, "nutrientes": {},
        })
        if valor is not None:
            entrada["nutrientes"][nutriente] = float(valor)
    cursor.execute(
        "SELECT producto_id, MIN(COALESCE(precio_por_kg, precio_por_l)) "
        "FROM dbo.producto_precio_neto "
        "WHERE precio_por_kg IS NOT NULL OR precio_por_l IS NOT NULL "
        "GROUP BY producto_id"
    )
    precios = dict(cursor.fetchall())
    alimentos = []
    excluidos = []
    for pid, datos in nutrientes.items():
        precio = precios.get(pid)
        if precio is None:
            excluidos.append((datos["nombre"], "sin precio vigente"))
            continue
        if any(datos["nutrientes"].get(n) is None for n in NUTRIENTES):
            faltantes = [n for n in NUTRIENTES if datos["nutrientes"].get(n) is None]
            excluidos.append((datos["nombre"], f"sin valor CENAN: {faltantes}"))
            continue
        datos["precio_por_gramo"] = round(float(precio) / 1000.0, 5)
        datos["desperdicio"] = 0.0
        datos["m_gramos"] = 50.0
        datos["M_gramos"] = 3500.0
        alimentos.append(datos)
    return alimentos, excluidos


def main() -> None:
    cn = conectar()
    alimentos, excluidos = cargar_alimentos(cn)
    cn.close()
    print(f"alimentos con data completa: {len(alimentos)} | excluidos: {excluidos}")
    solucion = resolver(
        alimentos, REQUERIMIENTOS_TEMPORALES, "balanceado",
        margen_abarrote=10.0, escala_hogar=4.0,
        grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
    )
    print(f"estado: {solucion['estado']} | perfil: {solucion['perfil']}")
    if solucion["estado"].startswith("optimo"):
        print(f"costo alimentos: S/ {solucion['costo_alimentos']} | "
              f"costo total: S/ {solucion['costo_total']}")
        for alimento in solucion["alimentos"]:
            print(f"  {alimento['nombre']}: {alimento['gramos']} g | "
                  f"S/ {alimento['costo']}")
        for nutriente, valor in solucion["nutrientes"].items():
            requerido = REQUERIMIENTOS_TEMPORALES[nutriente]
            pct = round(100 * valor / requerido, 1)
            print(f"  {nutriente}: {valor} ({pct}% del requerimiento)")


if __name__ == "__main__":
    main()
