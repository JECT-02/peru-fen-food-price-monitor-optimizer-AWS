import boto3


def handler(evento, contexto) -> dict:
    dynamodb = boto3.resource("dynamodb")
    tabla = dynamodb.Table(evento["tabla"])
    athena = boto3.client("athena")
    escritos = 0
    siguiente = None
    while True:
        consulta = {"QueryExecutionId": evento["query_execution_id"]}
        if siguiente:
            consulta["NextToken"] = siguiente
        resultados = athena.get_query_results(**consulta)
        columnas = [
            col["Label"]
            for col in resultados["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]
        ]
        for fila in resultados["ResultSet"]["Rows"]:
            valores = [
                dato.get("VarCharValue", dato.get("NumericValue", ""))
                for dato in fila["Data"]
            ]
            if valores == columnas or not any(valores):
                continue
            datos = dict(zip(columnas, valores))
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
        siguiente = resultados.get("NextToken")
        if not siguiente:
            break
    return {"escritos": escritos}
