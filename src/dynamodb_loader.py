import boto3


def handler(evento, contexto) -> dict:
    dynamodb = boto3.resource("dynamodb")
    tabla = dynamodb.Table(evento["tabla"])
    athena = boto3.client("athena")
    resultados = athena.get_query_results(
        QueryExecutionId=evento["query_execution_id"]
    )
    columnas = [col["Label"] for col in resultados["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]]
    filas = resultados["ResultSet"]["Rows"][1:]
    escritos = 0
    for fila in filas:
        datos = {
            col: dato.get("VarCharValue", dato.get("NumericValue", ""))
            for col, dato in zip(columnas, fila["Data"])
        }
        comida = datos["canonical_food_id"]
        item = {
            "pk": f"PRICE#{comida}",
            "fecha": datos["fecha"],
            "precio_min": datos["precio_min"],
            "precio_max": datos["precio_max"],
            "precio_mediana": datos["precio_mediana"],
            "fuente": datos.get("fuente") or "gold",
        }
        for campo in ("cambio_7d", "cambio_30d"):
            valor = datos.get(campo)
            if valor not in (None, ""):
                item[campo] = valor
        tabla.put_item(Item=item)
        escritos += 1
    return {"escritos": escritos}
