import time

import boto3

TTL_HISTORIA_SEGUNDOS = 90 * 24 * 3600


def handler(evento, contexto) -> dict:
    dynamodb = boto3.resource("dynamodb")
    tabla = dynamodb.Table(evento["tabla"])
    athena = boto3.client("athena")
    escritos = 0
    expires_at = int(time.time()) + TTL_HISTORIA_SEGUNDOS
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
            fuente = datos.get("fuente") or "gold"
            item = {
                "pk": f"PRICE#{comida}",
                "fecha": datos["fecha"],
                "precio_min": datos["precio_min"],
                "precio_max": datos["precio_max"],
                "precio_mediana": datos["precio_mediana"],
                "fuente": fuente,
            }
            for campo in ("cambio_7d", "cambio_30d"):
                valor = datos.get(campo)
                if valor not in (None, ""):
                    item[campo] = valor
            tabla.put_item(Item=item)
            tabla.put_item(Item={
                "pk": f"HIST#{comida}",
                "fecha": datos["fecha"],
                "precio_min": datos["precio_min"],
                "precio_max": datos["precio_max"],
                "precio_mediana": datos["precio_mediana"],
                "fuente": fuente,
                "expires_at": expires_at,
            })
            escritos += 1
        siguiente = resultados.get("NextToken")
        if not siguiente:
            break
    return {"escritos": escritos}
