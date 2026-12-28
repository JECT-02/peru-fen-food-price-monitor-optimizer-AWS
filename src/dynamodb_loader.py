import time

import boto3

TTL_HISTORIA_SEGUNDOS = 365 * 24 * 3600


def leer_filas(athena, query_execution_id: str) -> list:
    filas = []
    siguiente = None
    while True:
        consulta = {"QueryExecutionId": query_execution_id}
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
            filas.append(dict(zip(columnas, valores)))
        siguiente = resultados.get("NextToken")
        if not siguiente:
            return filas


def _limpiar_precios_heredados(tabla, comida: str) -> None:
    pk = f"PRICE#{comida}"
    consulta = {
        "KeyConditionExpression": "pk = :pk",
        "ExpressionAttributeValues": {":pk": pk},
    }
    while True:
        respuesta = tabla.query(**consulta)
        for item in respuesta.get("Items", []):
            fecha = item.get("fecha")
            if fecha and fecha != "actual":
                tabla.delete_item(Key={"pk": pk, "fecha": fecha})
        siguiente = respuesta.get("LastEvaluatedKey")
        if not siguiente:
            return
        consulta = {**consulta, "ExclusiveStartKey": siguiente}


def handler(evento, contexto) -> dict:
    dynamodb = boto3.resource("dynamodb")
    tabla = dynamodb.Table(evento["tabla"])
    athena = boto3.client("athena")
    filas = leer_filas(athena, evento["query_execution_id"])
    expires_at = int(time.time()) + TTL_HISTORIA_SEGUNDOS
    ultima_fecha = {}
    for datos in filas:
        comida = datos["canonical_food_id"]
        if (comida not in ultima_fecha
                or datos["fecha"] >= ultima_fecha[comida]):
            ultima_fecha[comida] = datos["fecha"]
    for comida in ultima_fecha:
        _limpiar_precios_heredados(tabla, comida)
    escritos = 0
    for datos in filas:
        comida = datos["canonical_food_id"]
        fuente = datos.get("fuente") or "gold"
        if datos["fecha"] == ultima_fecha[comida]:
            item = {
                "pk": f"PRICE#{comida}",
                "fecha": "actual",
                "fecha_precio": datos["fecha"],
                "precio_min": datos["precio_min"],
                "precio_max": datos["precio_max"],
                "precio_mediana": datos["precio_mediana"],
                "fuente": fuente,
                "unidad": datos.get("unidad") or "kg",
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
            "unidad": datos.get("unidad") or "kg",
            "expires_at": expires_at,
        })
        escritos += 1
    return {"escritos": escritos}
