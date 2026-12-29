import hashlib
import json
import math
import os
import re
import time

from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

QUOTA_DIARIA_DEFAULT = 200
TTL_SEGUNDOS = 48 * 3600
ALPHA_MAX_MENSAJES_DEFAULT = 5
ALPHA_TTL_SEGUNDOS = 30 * 24 * 3600
ALPHA_LIMITE_MENSAJE = (
    "Alcanzaste el limite de uso de esta prueba. Escribenos tus comentarios "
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


def _consumir_con_limite(tabla, key: dict, campo: str, limite: int,
                         ttl_segundos: int) -> bool:
    try:
        respuesta = tabla.update_item(
            Key=key,
            UpdateExpression=f"SET expires_at = :ttl ADD {campo} :uno",
            ConditionExpression=(
                f"attribute_not_exists({campo}) OR {campo} < :limite"),
            ExpressionAttributeValues={
                ":uno": 1,
                ":limite": limite,
                ":ttl": int(time.time()) + ttl_segundos,
            },
            ReturnValues="UPDATED_NEW",
        )
    except ClientError as error:
        codigo = error.response.get("Error", {}).get("Code")
        if codigo == "ConditionalCheckFailedException":
            return False
        raise
    atributos = (respuesta or {}).get("Attributes", {})
    if campo in atributos:
        usado = _token_entero(atributos[campo])
        return usado is not None and usado <= limite
    return True


def contador_quota(dynamodb, tabla_nombre, fecha, limite: int) -> bool:
    tabla = dynamodb.Table(tabla_nombre)
    return _consumir_con_limite(
        tabla, {"pk": f"QUOTA#{fecha}", "fecha": fecha},
        "generados", limite, TTL_SEGUNDOS)


def config_alpha_hashes(config: dict) -> set:
    return {
        valor.strip().lower()
        for valor in str(config.get("ALPHA_CODIGOS_HASH", "")).split(",")
        if valor.strip()
    }


def hash_codigo_alpha(codigo: str) -> str:
    return hashlib.sha256(str(codigo).strip().upper().encode()).hexdigest()


def _bandera_activa(valor) -> bool:
    return str(valor or "").strip().lower() in ("1", "true", "si", "yes")


def requiere_nombres(config: dict) -> bool:
    return _bandera_activa(config.get("NOMBRES_OBLIGATORIOS"))


def es_titular(nombre, apellido) -> bool:
    return (str(nombre or "").strip().upper() == "JECT"
            and str(apellido or "").strip().upper() == "CRUZ")


def verificar_codigo_alpha(config: dict, codigo) -> dict:
    hashes = config_alpha_hashes(config)
    if hashes:
        if not isinstance(codigo, str) or not codigo.strip():
            return {"ok": False, "motivo": "codigo requerido"}
        huella = hash_codigo_alpha(codigo)
        if huella not in hashes:
            return {"ok": False, "motivo": "codigo invalido"}
        return {"ok": True, "hash": huella, "activo": True}
    if _bandera_activa(config.get("ALPHA_AUTO")):
        if not isinstance(codigo, str):
            return {"ok": False, "motivo": "identificador anonimo requerido"}
        limpio = codigo.strip()
        if (len(limpio) < 8 or len(limpio) > 128
                or not re.fullmatch(r"[A-Za-z0-9._:-]+", limpio)):
            return {"ok": False, "motivo": "identificador anonimo requerido"}
        return {"ok": True, "hash": hash_codigo_alpha(limpio),
                "activo": True}
    return {"ok": True, "hash": None, "activo": False}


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
    return _consumir_con_limite(
        tabla, {"pk": f"ALPHA#{huella}", "fecha": "actual"},
        "mensajes", limite, ALPHA_TTL_SEGUNDOS)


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
    elif isinstance(dato, (int, float, Decimal)):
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


def estimar_tokens(mensajes: list, max_tokens: int) -> int:
    try:
        texto = json.dumps(mensajes, ensure_ascii=False)
    except (TypeError, ValueError):
        texto = str(mensajes)
    return max(1, len(texto.encode("utf-8")) // 3 + int(max_tokens))


def _ajustar_tokens(tabla, key: dict, cantidad: int,
                    ttl_segundos: int) -> None:
    if cantidad == 0:
        return
    tabla.update_item(
        Key=key,
        UpdateExpression="SET expires_at = :ttl ADD tokens :cant",
        ExpressionAttributeValues={
            ":cant": int(cantidad),
            ":ttl": int(time.time()) + ttl_segundos,
        },
        ReturnValues="UPDATED_NEW",
    )


def _ajustar_tokens_limite(tabla, key: dict, cantidad: int, limite: int,
                           ttl_segundos: int) -> None:
    if cantidad == 0:
        return
    if not limite:
        _ajustar_tokens(tabla, key, cantidad, ttl_segundos)
        return
    forzar_limite = False
    try:
        respuesta = tabla.update_item(
            Key=key,
            UpdateExpression="SET expires_at = :ttl ADD tokens :cant",
            ConditionExpression=(
                "attribute_not_exists(tokens) OR tokens <= :tope"),
            ExpressionAttributeValues={
                ":cant": int(cantidad),
                ":tope": limite - int(cantidad),
                ":ttl": int(time.time()) + ttl_segundos,
            },
            ReturnValues="UPDATED_NEW",
        )
    except ClientError as error:
        codigo = error.response.get("Error", {}).get("Code")
        if codigo != "ConditionalCheckFailedException":
            raise
        respuesta = None
        forzar_limite = True
    atributos = (respuesta or {}).get("Attributes", {})
    if not forzar_limite and "tokens" in atributos:
        actual = _token_entero(atributos.get("tokens"))
        forzar_limite = actual is None or actual > limite
    if forzar_limite:
        tabla.update_item(
            Key=key,
            UpdateExpression="SET tokens = :limite, expires_at = :ttl",
            ExpressionAttributeValues={
                ":limite": limite,
                ":ttl": int(time.time()) + ttl_segundos,
            },
            ReturnValues="UPDATED_NEW",
        )


def _reservar_contador(tabla, key: dict, limite: int, cantidad: int,
                       ttl_segundos: int) -> bool:
    try:
        respuesta = tabla.update_item(
            Key=key,
            UpdateExpression="SET expires_at = :ttl ADD tokens :cant",
            ConditionExpression=(
                "attribute_not_exists(tokens) OR tokens <= :tope"),
            ExpressionAttributeValues={
                ":cant": cantidad,
                ":tope": limite - cantidad,
                ":ttl": int(time.time()) + ttl_segundos,
            },
            ReturnValues="UPDATED_NEW",
        )
    except ClientError as error:
        codigo = error.response.get("Error", {}).get("Code")
        if codigo == "ConditionalCheckFailedException":
            return False
        raise
    atributos = (respuesta or {}).get("Attributes", {})
    if "tokens" in atributos:
        usado = _token_entero(atributos["tokens"])
        if usado is None or usado > limite:
            try:
                _ajustar_tokens(tabla, key, -cantidad, ttl_segundos)
            except Exception:
                pass
            return False
    return True


def reservar_tokens(dynamodb, tabla_nombre: str, fecha: str, config: dict,
                    huella_alpha: str | None, cantidad: int) -> int | None:
    limite_global = _limite_entero(config.get("QUOTA_TOKENS_DIARIA"), 0)
    limite_alpha = _limite_entero(config.get("ALPHA_MAX_TOKENS"), 0)
    if not limite_global and not (huella_alpha and limite_alpha):
        return 0
    limites = [l for l in (limite_global,
                           limite_alpha if huella_alpha else 0) if l]
    cantidad = max(1, min(int(cantidad), *limites))
    tabla = dynamodb.Table(tabla_nombre)
    clave_quota = {"pk": f"QUOTA#{fecha}", "fecha": fecha}
    reservado_global = False
    try:
        if limite_global:
            if not _reservar_contador(tabla, clave_quota, limite_global,
                                      cantidad, TTL_SEGUNDOS):
                return None
            reservado_global = True
        elif huella_alpha:
            _ajustar_tokens(tabla, clave_quota, cantidad, TTL_SEGUNDOS)
            reservado_global = True
        if huella_alpha:
            clave_alpha = {"pk": f"ALPHA#{huella_alpha}", "fecha": "actual"}
            if limite_alpha:
                if not _reservar_contador(
                        tabla, clave_alpha, limite_alpha, cantidad,
                        ALPHA_TTL_SEGUNDOS):
                    if reservado_global:
                        _ajustar_tokens(
                            tabla, clave_quota, -cantidad, TTL_SEGUNDOS)
                    return None
            else:
                _ajustar_tokens(
                    tabla, clave_alpha, cantidad, ALPHA_TTL_SEGUNDOS)
    except Exception:
        if reservado_global:
            try:
                _ajustar_tokens(
                    tabla, clave_quota, -cantidad, TTL_SEGUNDOS)
            except Exception:
                pass
        raise
    return cantidad


def liberar_reserva_tokens(dynamodb, tabla_nombre: str, fecha: str,
                           huella_alpha: str | None,
                           reservado: int) -> None:
    if not reservado:
        return
    tabla = dynamodb.Table(tabla_nombre)
    _ajustar_tokens(
        tabla, {"pk": f"QUOTA#{fecha}", "fecha": fecha},
        -reservado, TTL_SEGUNDOS)
    if huella_alpha:
        _ajustar_tokens(
            tabla, {"pk": f"ALPHA#{huella_alpha}", "fecha": "actual"},
            -reservado, ALPHA_TTL_SEGUNDOS)


def liquidar_tokens(dynamodb, tabla_nombre: str, fecha: str, config: dict,
                    uso: dict, huella_alpha: str | None,
                    reservado: int) -> int:
    if not isinstance(uso, dict):
        uso = {"input_tokens": 0, "output_tokens": 0}
    actual = int(uso.get("input_tokens", 0) or 0) + int(
        uso.get("output_tokens", 0) or 0)
    delta = actual - int(reservado or 0)
    if delta:
        limite_global = _limite_entero(config.get("QUOTA_TOKENS_DIARIA"), 0)
        limite_alpha = _limite_entero(config.get("ALPHA_MAX_TOKENS"), 0)
        tabla = dynamodb.Table(tabla_nombre)
        _ajustar_tokens_limite(
            tabla, {"pk": f"QUOTA#{fecha}", "fecha": fecha},
            delta, limite_global, TTL_SEGUNDOS)
        if huella_alpha:
            _ajustar_tokens_limite(
                tabla, {"pk": f"ALPHA#{huella_alpha}", "fecha": "actual"},
                delta, limite_alpha, ALPHA_TTL_SEGUNDOS)
    return actual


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
        UpdateExpression="SET expires_at = :ttl ADD tokens :total",
        ExpressionAttributeValues={
            ":total": total,
            ":ttl": ahora + TTL_SEGUNDOS,
        },
        ReturnValues="UPDATED_NEW",
    )
    if huella_alpha:
        tabla.update_item(
            Key={"pk": f"ALPHA#{huella_alpha}", "fecha": "actual"},
            UpdateExpression="SET expires_at = :ttl ADD tokens :total",
            ExpressionAttributeValues={
                ":total": total,
                ":ttl": ahora + ALPHA_TTL_SEGUNDOS,
            },
            ReturnValues="UPDATED_NEW",
        )
    return total
