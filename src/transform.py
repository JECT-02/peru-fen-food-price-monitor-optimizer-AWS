from src.db import conectar
from src.presentaciones import clasificar


def cargar_filas(cn) -> list:
    cursor = cn.cursor()
    cursor.execute(
        "SELECT pp.precio_id, pp.producto_id, cb.cadena, pp.fecha_hora_consulta, "
        "pp.producto_encontrado, pp.presentacion, pp.precio_actual, pp.precio_normal "
        "FROM dbo.producto_precio pp "
        "JOIN dbo.consulta_bronze cb ON cb.consulta_id = pp.consulta_id "
        "ORDER BY pp.precio_id"
    )
    columnas = [d[0] for d in cursor.description]
    return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]


def marcar_duplicados(filas: list) -> list:
    vistas = set()
    for fila in filas:
        clave = (
            fila["producto_id"],
            fila["cadena"],
            (fila["producto_encontrado"] or "").strip(),
        )
        fila["duplicado"] = clave in vistas
        vistas.add(clave)
    return filas


def redondear(valor) -> float:
    return round(float(valor), 2)


def transformar(fila: dict) -> dict:
    nombre = fila["producto_encontrado"] or ""
    presentacion = fila["presentacion"] or ""
    precio = fila["precio_actual"]
    resultado = {
        "precio_id": fila["precio_id"],
        "producto_id": fila["producto_id"],
        "cadena": fila["cadena"],
        "fecha_hora_consulta": fila["fecha_hora_consulta"],
        "producto_encontrado": nombre,
        "presentacion_origen": presentacion,
        "tipo_presentacion": "indefinido",
        "cantidad_kg": None,
        "cantidad_l": None,
        "numero_unidades": None,
        "precio_actual": precio,
        "precio_normal": fila["precio_normal"],
        "precio_por_kg": None,
        "precio_por_l": None,
        "precio_por_unidad": None,
        "estado_dato": "valido",
        "motivo": None,
        "duplicado": fila["duplicado"],
    }
    if not nombre.strip() or precio is None:
        resultado["estado_dato"] = "descartado"
        resultado["motivo"] = "vacio"
        return resultado
    precio = float(precio)
    clasificacion = clasificar(nombre, presentacion)
    resultado["tipo_presentacion"] = clasificacion["tipo"]
    if clasificacion["peso"] is not None:
        if clasificacion["unidad_peso"] == "kg":
            resultado["cantidad_kg"] = clasificacion["peso"]
        else:
            resultado["cantidad_l"] = clasificacion["peso"]
        if clasificacion["peso"] > 0:
            precio_base = precio / clasificacion["peso"]
            if clasificacion["unidad_peso"] == "kg":
                resultado["precio_por_kg"] = redondear(precio_base)
            else:
                resultado["precio_por_l"] = redondear(precio_base)
    if clasificacion["numero_unidades"] is not None and clasificacion["numero_unidades"] > 0:
        resultado["numero_unidades"] = clasificacion["numero_unidades"]
        resultado["precio_por_unidad"] = redondear(precio / clasificacion["numero_unidades"])
    if clasificacion["tipo"] == "indefinido":
        resultado["estado_dato"] = "incompleto"
        resultado["motivo"] = "presentacion_sin_peso_ni_unidad"
    return resultado


def guardar(cn, transformadas: list) -> dict:
    cursor = cn.cursor()
    resumen = {"insertados": 0, "descartados": 0, "duplicados": 0, "incompletos": 0}
    for fila in transformadas:
        if fila["estado_dato"] == "descartado":
            resumen["descartados"] += 1
            continue
        if fila["duplicado"]:
            resumen["duplicados"] += 1
            continue
        if fila["estado_dato"] == "incompleto":
            resumen["incompletos"] += 1
        cursor.execute(
            "DELETE FROM dbo.producto_precio_neto WHERE precio_id = ?",
            fila["precio_id"],
        )
        cursor.execute(
            "INSERT INTO dbo.producto_precio_neto "
            "(precio_id, producto_id, cadena, fecha_hora_consulta, producto_encontrado, "
            "presentacion_origen, tipo_presentacion, cantidad_kg, cantidad_l, "
            "numero_unidades, precio_actual, precio_normal, precio_por_kg, precio_por_l, "
            "precio_por_unidad, estado_dato, motivo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            fila["precio_id"], fila["producto_id"], fila["cadena"],
            fila["fecha_hora_consulta"], fila["producto_encontrado"],
            fila["presentacion_origen"], fila["tipo_presentacion"], fila["cantidad_kg"],
            fila["cantidad_l"], fila["numero_unidades"], fila["precio_actual"],
            fila["precio_normal"], fila["precio_por_kg"], fila["precio_por_l"],
            fila["precio_por_unidad"], fila["estado_dato"], fila["motivo"],
        )
        resumen["insertados"] += 1
    cn.commit()
    return resumen


def main() -> None:
    cn = conectar()
    filas = marcar_duplicados(cargar_filas(cn))
    transformadas = [transformar(fila) for fila in filas]
    resumen = guardar(cn, transformadas)
    print(f"transform: {resumen}")
    cursor = cn.cursor()
    cursor.execute(
        "SELECT tipo_presentacion, COUNT(*) FROM dbo.producto_precio_neto "
        "GROUP BY tipo_presentacion ORDER BY 2 DESC"
    )
    for fila in cursor.fetchall():
        print(f"  {fila[0]}: {fila[1]}")
    cn.close()


if __name__ == "__main__":
    main()
