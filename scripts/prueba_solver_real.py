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
HOGAR = ("adulto_varon_30_59", "adulto_mujer_30_49", "nino_varon_7", "nina_mujer_5")
DIAS_SEMANA = 7


def requerimientos_hogar(cn) -> dict:
    cursor = cn.cursor()
    marcadores = ",".join("?" for _ in HOGAR)
    cursor.execute(
        f"SELECT nutriente, SUM(cantidad_diaria) FROM dbo.requerimiento_diario "
        f"WHERE grupo_etario IN ({marcadores}) GROUP BY nutriente",
        HOGAR,
    )
    diarios = dict(cursor.fetchall())
    return {n: round(float(diarios[n]) * DIAS_SEMANA, 2) for n in NUTRIENTES}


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
        "WITH recientes AS ("
        "  SELECT producto_id, cadena, MAX(fecha_hora_consulta) AS ultima "
        "  FROM dbo.producto_precio_neto GROUP BY producto_id, cadena"
        ") "
        "SELECT n.producto_id, MIN(COALESCE(n.precio_por_kg, n.precio_por_l)) "
        "FROM dbo.producto_precio_neto n "
        "JOIN recientes r ON r.producto_id = n.producto_id "
        "  AND r.cadena = n.cadena AND r.ultima = n.fecha_hora_consulta "
        "WHERE n.precio_por_kg IS NOT NULL OR n.precio_por_l IS NOT NULL "
        "GROUP BY n.producto_id"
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
    requerimientos = requerimientos_hogar(cn)
    cn.close()
    print(f"alimentos con data completa: {len(alimentos)} | excluidos: {excluidos}")
    print(f"requerimientos semanales del hogar: {requerimientos}")
    solucion = resolver(
        alimentos, requerimientos, "balanceado",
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
            requerido = requerimientos[nutriente]
            pct = round(100 * valor / requerido, 1)
            print(f"  {nutriente}: {valor} ({pct}% del requerimiento)")


if __name__ == "__main__":
    main()
