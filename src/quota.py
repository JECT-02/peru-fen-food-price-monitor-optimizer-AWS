import os
import time

import boto3

QUOTA_DIARIA_DEFAULT = 200
TTL_SEGUNDOS = 48 * 3600


def cargar_configuracion() -> dict:
    configuracion = dict(os.environ)
    raiz = os.environ.get("PARAM_ROOT")
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") and raiz:
        cliente = boto3.client("ssm")
        paginador = cliente.get_paginator("get_parameters_by_path")
        for pagina in paginador.paginate(Path=raiz, Recursive=True):
            for parametro in pagina["Parameters"]:
                configuracion[parametro["Name"].split("/")[-1]] = parametro["Value"]
    return configuracion


def contador_quota(dynamodb, tabla_nombre, fecha, limite: int) -> bool:
    tabla = dynamodb.Table(tabla_nombre)
    respuesta = tabla.update_item(
        Key={"pk": f"QUOTA#{fecha}", "fecha": fecha},
        UpdateExpression="ADD generados :uno SET expires_at :ttl",
        ExpressionAttributeValues={
            ":uno": 1,
            ":ttl": int(time.time()) + TTL_SEGUNDOS,
        },
        ReturnValues="UPDATED_NEW",
    )
    return int(respuesta["Attributes"]["generados"]) <= limite
