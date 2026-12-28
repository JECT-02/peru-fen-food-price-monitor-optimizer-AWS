import hashlib
import math
import os
import time

import boto3

QUOTA_DIARIA_DEFAULT = 200
TTL_SEGUNDOS = 48 * 3600
ALPHA_MAX_MENSAJES_DEFAULT = 5
ALPHA_TTL_SEGUNDOS = 30 * 24 * 3600
ALPHA_LIMITE_MENSAJE = (
    "Alcanzaste el limite de la prueba alpha. Escribenos tus comentarios "
    "para mejorar la app."
)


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


def config_alpha_hashes(config: dict) -> set:
    return {
        valor.strip().lower()
        for valor in str(config.get("ALPHA_CODIGOS_HASH", "")).split(",")
        if valor.strip()
    }


def hash_codigo_alpha(codigo: str) -> str:
    return hashlib.sha256(str(codigo).strip().upper().encode()).hexdigest()


def verificar_codigo_alpha(config: dict, codigo) -> dict:
    hashes = config_alpha_hashes(config)
    if not hashes:
        return {"ok": True, "hash": None, "activo": False}
    if not isinstance(codigo, str) or not codigo.strip():
        return {"ok": False, "motivo": "codigo alpha requerido"}
    huella = hash_codigo_alpha(codigo)
    if huella not in hashes:
        return {"ok": False, "motivo": "codigo alpha invalido"}
    return {"ok": True, "hash": huella, "activo": True}


def _leer_item(tabla, pk: str, fecha: str) -> dict:
    try:
        return tabla.get_item(Key={"pk": pk, "fecha": fecha}).get("Item", {})
    except AttributeError:
        return {}


def _limite_entero(valor, por_defecto: int = 0) -> int:
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return por_defecto
    return numero if numero > 0 else por_defecto


def _contador(item: dict, campo: str) -> int | None:
    dato = item.get(campo, 0)
    if dato is None or dato == "":
        return 0
    return _token_entero(dato)


def consumir_mensaje_alpha(dynamodb, tabla_nombre: str, huella: str,
                           config: dict) -> bool:
    tabla = dynamodb.Table(tabla_nombre)
    limite = _limite_entero(
        config.get("ALPHA_MAX_MENSAJES"), ALPHA_MAX_MENSAJES_DEFAULT)
    item = _leer_item(tabla, f"ALPHA#{huella}", "actual")
    usados_previos = _contador(item, "mensajes")
    if usados_previos is None or usados_previos >= limite:
        return False
    respuesta = tabla.update_item(
        Key={"pk": f"ALPHA#{huella}", "fecha": "actual"},
        UpdateExpression="ADD mensajes :uno SET expires_at :ttl",
        ExpressionAttributeValues={
            ":uno": 1,
            ":ttl": int(time.time()) + ALPHA_TTL_SEGUNDOS,
        },
        ReturnValues="UPDATED_NEW",
    )
    atributos = respuesta.get("Attributes", {})
    usados = _contador(atributos, "mensajes")
    return usados is not None and usados <= limite


def mensajes_alpha_disponibles(dynamodb, tabla_nombre: str, huella: str,
                               config: dict) -> bool:
    limite = _limite_entero(
        config.get("ALPHA_MAX_MENSAJES"), ALPHA_MAX_MENSAJES_DEFAULT)
    tabla = dynamodb.Table(tabla_nombre)
    item = _leer_item(tabla, f"ALPHA#{huella}", "actual")
    usados = _contador(item, "mensajes")
    return usados is not None and usados < limite


def devolver_mensaje_alpha(dynamodb, tabla_nombre: str, huella: str) -> None:
    tabla = dynamodb.Table(tabla_nombre)
    tabla.update_item(
        Key={"pk": f"ALPHA#{huella}", "fecha": "actual"},
        UpdateExpression="ADD mensajes :menos",
        ExpressionAttributeValues={":menos": -1},
    )


def liberar_cuota_global(dynamodb, tabla_nombre: str, fecha: str) -> None:
    tabla = dynamodb.Table(tabla_nombre)
    tabla.update_item(
        Key={"pk": f"QUOTA#{fecha}", "fecha": fecha},
        UpdateExpression="ADD generados :menos",
        ExpressionAttributeValues={":menos": -1},
    )


def tokens_alpha_disponibles(dynamodb, tabla_nombre: str, huella: str,
                             config: dict) -> bool:
    limite = _limite_entero(config.get("ALPHA_MAX_TOKENS"), 0)
    if not limite:
        return True
    tabla = dynamodb.Table(tabla_nombre)
    item = _leer_item(tabla, f"ALPHA#{huella}", "actual")
    tokens = _contador(item, "tokens")
    return tokens is not None and tokens < limite


def tokens_globales_disponibles(dynamodb, tabla_nombre: str, fecha: str,
                                config: dict) -> bool:
    limite = _limite_entero(config.get("QUOTA_TOKENS_DIARIA"), 0)
    if not limite:
        return True
    tabla = dynamodb.Table(tabla_nombre)
    item = _leer_item(tabla, f"QUOTA#{fecha}", fecha)
    tokens = _contador(item, "tokens")
    return tokens is not None and tokens < limite


def _token_entero(dato) -> int | None:
    if isinstance(dato, bool):
        return None
    if isinstance(dato, str):
        try:
            numero = float(dato.strip())
        except ValueError:
            return None
    elif isinstance(dato, (int, float)):
        numero = float(dato)
    else:
        return None
    if not math.isfinite(numero) or numero < 0:
        return None
    return int(numero)


def extraer_uso_tokens(crudo: dict) -> dict:
    if not isinstance(crudo, dict):
        return {"input_tokens": 0, "output_tokens": 0}
    uso = crudo.get("usage")
    if not isinstance(uso, dict):
        return {"input_tokens": 0, "output_tokens": 0}

    def valor(*claves) -> int:
        for clave in claves:
            token = _token_entero(uso.get(clave))
            if token is not None:
                return token
        return 0

    return {
        "input_tokens": valor("input_tokens", "prompt_tokens", "inputTokens"),
        "output_tokens": valor("output_tokens", "completion_tokens",
                               "outputTokens"),
    }


def registrar_uso_tokens(dynamodb, tabla_nombre: str, fecha: str,
                         config: dict, uso: dict,
                         huella_alpha: str | None = None) -> int:
    if not isinstance(uso, dict):
        return 0
    total = int(uso.get("input_tokens", 0) or 0) + int(
        uso.get("output_tokens", 0) or 0)
    if total <= 0:
        return 0
    tabla = dynamodb.Table(tabla_nombre)
    ahora = int(time.time())
    tabla.update_item(
        Key={"pk": f"QUOTA#{fecha}", "fecha": fecha},
        UpdateExpression="ADD tokens :total SET expires_at :ttl",
        ExpressionAttributeValues={
            ":total": total,
            ":ttl": ahora + TTL_SEGUNDOS,
        },
        ReturnValues="UPDATED_NEW",
    )
    if huella_alpha:
        tabla.update_item(
            Key={"pk": f"ALPHA#{huella_alpha}", "fecha": "actual"},
            UpdateExpression="ADD tokens :total SET expires_at :ttl",
            ExpressionAttributeValues={
                ":total": total,
                ":ttl": ahora + ALPHA_TTL_SEGUNDOS,
            },
            ReturnValues="UPDATED_NEW",
        )
    return total
