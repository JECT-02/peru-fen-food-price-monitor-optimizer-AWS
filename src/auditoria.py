from src.db import conectar
from src.transform import guardar, cargar_filas, marcar_duplicados, transformar


def cobertura(cn) -> list:
    cursor = cn.cursor()
    cursor.execute(
        "SELECT p.nombre_canonico, COUNT(n.precio_neto_id) AS registros, "
        "COUNT(DISTINCT n.cadena) AS tiendas "
        "FROM dbo.producto p "
        "LEFT JOIN dbo.producto_precio_neto n ON n.producto_id = p.producto_id "
        "GROUP BY p.nombre_canonico "
        "ORDER BY tiendas, p.nombre_canonico"
    )
    return cursor.fetchall()


def valores_nulos(cn) -> list:
    cursor = cn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM dbo.producto_precio_neto "
        "WHERE precio_actual IS NULL OR producto_encontrado IS NULL"
    )
    return cursor.fetchall()


def fuera_de_rango(cn) -> list:
    cursor = cn.cursor()
    cursor.execute(
        "WITH medias AS ("
        "  SELECT producto_id, cadena, precio_por_kg, precio_por_l, "
        "         CASE WHEN precio_por_kg IS NOT NULL THEN precio_por_kg ELSE precio_por_l END AS precio_base, "
        "         AVG(CASE WHEN precio_por_kg IS NOT NULL THEN precio_por_kg ELSE precio_por_l END) "
        "           OVER (PARTITION BY producto_id) AS promedio_producto "
        "  FROM dbo.producto_precio_neto "
        "  WHERE precio_por_kg IS NOT NULL OR precio_por_l IS NOT NULL"
        ") "
        "SELECT p.nombre_canonico, m.cadena, m.promedio_producto, m.precio_base "
        "FROM medias m JOIN dbo.producto p ON p.producto_id = m.producto_id "
        "WHERE m.promedio_producto > 0 AND "
        "(m.precio_base > 2 * m.promedio_producto OR m.precio_base < 0.5 * m.promedio_producto) "
        "ORDER BY p.nombre_canonico, m.cadena"
    )
    return cursor.fetchall()


def saltos_entre_corridas(cn) -> list:
    cursor = cn.cursor()
    cursor.execute(
        "WITH dias AS ("
        "  SELECT producto_id, cadena, CAST(fecha_hora_consulta AS date) AS fecha, "
        "         CASE WHEN precio_por_kg IS NOT NULL THEN precio_por_kg ELSE precio_por_l END AS precio_base "
        "  FROM dbo.producto_precio_neto "
        "  WHERE precio_por_kg IS NOT NULL OR precio_por_l IS NOT NULL"
        "), extremos AS ("
        "  SELECT producto_id, cadena, MIN(precio_base) AS minimo, MAX(precio_base) AS maximo "
        "  FROM dias GROUP BY producto_id, cadena"
        ") "
        "SELECT p.nombre_canonico, e.cadena, e.minimo, e.maximo, "
        "       (e.maximo / e.minimo - 1) * 100 AS variacion_pct "
        "FROM extremos e JOIN dbo.producto p ON p.producto_id = e.producto_id "
        "WHERE e.minimo > 0 AND (e.maximo / e.minimo) >= 4 "
        "ORDER BY variacion_pct DESC"
    )
    return cursor.fetchall()


def main() -> None:
    cn = conectar()
    filas = marcar_duplicados(cargar_filas(cn))
    resumen = guardar(cn, [transformar(fila) for fila in filas])
    print(f"transform aplicado: {resumen}")
    nulos = valores_nulos(cn)
    print(f"\nvalores nulos: {nulos[0][0]}")
    print("\nCOBERTURA (producto: registros / tiendas):")
    for fila in cobertura(cn):
        print(f"  {fila.nombre_canonico}: {fila.registros} / {fila.tiendas}")
    print("\nFUERA DE RANGO (>2x o <0.5x del promedio del producto):")
    for fila in fuera_de_rango(cn):
        print(f"  {fila.nombre_canonico} | {fila.cadena} | base S/ {fila.precio_base} vs promedio S/ {round(fila.promedio_producto, 2)}")
    print("\nSALTOS >300% ENTRE CORRIDAS (requiere mas de un dia):")
    for fila in saltos_entre_corridas(cn):
        print(f"  {fila.nombre_canonico} | {fila.cadena} | S/ {fila.minimo} -> S/ {fila.maximo} (+{round(fila.variacion_pct, 1)}%)")
    cn.close()


if __name__ == "__main__":
    main()
