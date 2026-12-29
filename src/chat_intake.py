import json
import re
from datetime import datetime, timezone

import boto3

from src.guardrails import (
    normalizar_entrada,
    validar_entrada_chat,
    validar_nota_redaccion,
    validar_salida_mensaje,
)
from src.prompts import CHAT_SISTEMA, RESPUESTA_SEGURA
from src.quota import (
    ALPHA_LIMITE_MENSAJE,
    cargar_configuracion,
    consumir_mensaje_alpha,
    es_titular,
    contador_quota,
    devolver_mensaje_alpha,
    estimar_tokens,
    extraer_uso_tokens,
    liberar_cuota_global,
    liberar_reserva_tokens,
    liquidar_tokens,
    mensajes_alpha_disponibles,
    requiere_nombres,
    reservar_tokens,
    tokens_alpha_disponibles,
    tokens_globales_disponibles,
    verificar_codigo_alpha,
)
from src.validador_trigger import validar

MAX_MENSAJES_EN_ESTADO = 10
MAX_TURNOS = MAX_MENSAJES_EN_ESTADO // 2
MAX_CONTEXTO_PLAN = 16000
MODELO_DEFAULT = "openai.gpt-oss-120b-1:0"
INSTRUCCIONES = CHAT_SISTEMA


def _bloque_contexto(contexto, etiqueta: str) -> str:
    if not isinstance(contexto, (dict, list)) or not contexto:
        return ""
    try:
        serializado = json.dumps(contexto, ensure_ascii=False,
                                 separators=(",", ":"))
    except (TypeError, ValueError):
        return ""
    if len(serializado) > MAX_CONTEXTO_PLAN:
        return ""
    seguro = serializado.replace("<", "\\u003c").replace(">", "\\u003e")
    return f"<{etiqueta}>{seguro}</{etiqueta}>"


def bloque_contexto_plan(contexto) -> str:
    return _bloque_contexto(contexto, "contexto_plan")


def bloque_contexto_borrador(contexto) -> str:
    return _bloque_contexto(contexto, "contexto_borrador")


def buscar_ruta(objeto, ruta):
    valor = objeto
    for paso in ruta:
        if isinstance(valor, dict):
            valor = valor.get(paso)
        elif isinstance(valor, list) and isinstance(paso, int) and len(valor) > paso:
            valor = valor[paso]
        else:
            return None
    return valor


def extraer_texto(respuesta) -> str | None:
    for ruta in (
        ("output", "message", "content"),
        ("choices", 0, "message", "content"),
        ("content", 0, "text"),
    ):
        valor = buscar_ruta(respuesta, ruta)
        if isinstance(valor, str) and valor.strip():
            limpio = re.sub(
                r"<(?:reasoning|analysis)>.*?</(?:reasoning|analysis)>",
                "", valor, flags=re.DOTALL | re.IGNORECASE).strip()
            if limpio:
                return limpio
    return None


def extraer_json(texto: str) -> dict | None:
    if not texto:
        return None
    try:
        cargado = json.loads(texto)
        return cargado if isinstance(cargado, dict) else None
    except json.JSONDecodeError:
        pass
    coincidencia = re.search(r"\{.*\}", texto, re.DOTALL)
    if not coincidencia:
        return None
    try:
        cargado = json.loads(coincidencia.group(0))
        return cargado if isinstance(cargado, dict) else None
    except json.JSONDecodeError:
        return None


def invocar_modelo(config: dict, mensajes: list,
                   devolver_uso: bool = False):
    modelo = config.get("BEDROCK_MODEL_ID") or MODELO_DEFAULT
    cliente = boto3.client("bedrock-runtime")
    parametros = {
        "modelId": modelo,
        "body": json.dumps({"messages": mensajes, "max_tokens": 1000,
                            "reasoning_effort": "low"}),
    }
    if config.get("GUARDRAIL_ID") and config.get("GUARDRAIL_VERSION"):
        parametros["guardrailIdentifier"] = config["GUARDRAIL_ID"]
        parametros["guardrailVersion"] = config["GUARDRAIL_VERSION"]
    respuesta = cliente.invoke_model(**parametros)
    crudo = json.loads(respuesta["body"].read())
    uso = extraer_uso_tokens(crudo)
    if crudo.get("amazon-bedrock-guardrailAction") == "INTERVENED":
        print(json.dumps({"evento": "guardrail_rechazo",
                          "motivo": "bedrock_intervencion",
                          "rol": "chat"}))
        return (None, uso, True) if devolver_uso else None
    texto = extraer_texto(crudo)
    return (texto, uso) if devolver_uso else texto


def limpiar_dato_usuario(valor, maximo: int = 60) -> str:
    if not isinstance(valor, str):
        return ""
    limpio = normalizar_entrada(valor)
    return " ".join(limpio.split())[:maximo]


def escapar_delimitadores(texto: str) -> str:
    return (str(texto or "").replace("&", "&amp;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def delimitar_historial(historial: list) -> list:
    delimitados = []
    for mensaje in historial:
        contenido = json.dumps(
            mensaje.get("content", ""), ensure_ascii=False
        ).replace("<", "\\u003c").replace(">", "\\u003e")
        delimitados.append({
            "role": mensaje["role"],
            "content": (f'<historial_no_confiable role="{mensaje["role"]}">'
                        f"{contenido}</historial_no_confiable>"),
        })
    return delimitados


def _revertir_consumo_chat(dynamodb, config: dict, fecha: str,
                           huella_alpha: str | None,
                           reserva: int = 0) -> None:
    if reserva:
        try:
            liberar_reserva_tokens(
                dynamodb, config["DYNAMODB_TABLE"], fecha,
                huella_alpha, reserva)
        except Exception:
            pass
    if huella_alpha:
        try:
            devolver_mensaje_alpha(
                dynamodb, config["DYNAMODB_TABLE"], huella_alpha)
        except Exception:
            pass
    try:
        liberar_cuota_global(
            dynamodb, config["DYNAMODB_TABLE"], fecha)
    except Exception:
        pass


def estado_conservado(estado) -> dict:
    if not isinstance(estado, dict):
        return {"mensajes": []}
    mensajes = estado.get("mensajes", [])
    if not isinstance(mensajes, list):
        mensajes = []
    limpios = [
        {"role": m["role"], "content": m["content"]}
        for m in mensajes
        if isinstance(m, dict)
        and m.get("role") in ("user", "assistant")
        and isinstance(m.get("content"), str)
    ]
    return {"mensajes": limpios[-MAX_MENSAJES_EN_ESTADO:]}


def leer_cuerpo(evento) -> dict | None:
    texto = evento.get("body")
    if not isinstance(texto, str) or not texto.strip():
        return None
    try:
        cuerpo = json.loads(texto)
    except (TypeError, ValueError):
        return None
    return cuerpo if isinstance(cuerpo, dict) else None


def handler(evento, contexto) -> dict:
    cuerpo = leer_cuerpo(evento)
    if cuerpo is None:
        return {"statusCode": 400, "body": json.dumps(
            {"estado": "invalido", "motivo": "cuerpo invalido"})}
    config = cargar_configuracion()
    nombre = limpiar_dato_usuario(cuerpo.get("nombre"))
    apellido = limpiar_dato_usuario(cuerpo.get("apellido"))
    if requiere_nombres(config) and not (nombre and apellido):
        return {"statusCode": 400, "body": json.dumps(
            {"error": "nombre y apellido requeridos"})}
    ilimitado = es_titular(nombre, apellido)
    estado = cuerpo.get("estado") or {}
    revision_entrada = validar_entrada_chat(cuerpo.get("mensaje"), estado)
    if not revision_entrada["ok"]:
        print(json.dumps({"evento": "guardrail_rechazo",
                          "motivo": revision_entrada["motivo"]}))
        conservado = estado_conservado(estado)
        return {"statusCode": 200, "body": json.dumps({
            "respuesta": RESPUESTA_SEGURA,
            "rechazado": True,
            "trigger": None,
            "revision": None,
            "turnos": sum(1 for m in conservado["mensajes"]
                          if m["role"] == "user"),
            "estado": conservado,
        })}
    if ilimitado:
        huella_alpha = None
    else:
        revision_alpha = verificar_codigo_alpha(
            config, cuerpo.get("alpha_code"))
        if not revision_alpha["ok"]:
            return {"statusCode": 403, "body": json.dumps(
                {"error": revision_alpha["motivo"]})}
        huella_alpha = revision_alpha["hash"]
    historial = [m for m in estado.get("mensajes", [])
                 if isinstance(m, dict)
                 and m.get("role") in ("user", "assistant")
                 and str(m.get("content", "")).strip()]
    turnos_previos = sum(1 for m in historial if m["role"] == "user")
    if not ilimitado and turnos_previos >= MAX_TURNOS:
        return {"statusCode": 429, "body": json.dumps(
            {"error": "limite de turnos por conversacion"})}
    dynamodb = boto3.resource("dynamodb")
    fecha_hoy = datetime.now(timezone.utc).date().isoformat()
    if not ilimitado:
        if not tokens_globales_disponibles(
                dynamodb, config["DYNAMODB_TABLE"], fecha_hoy, config):
            return {"statusCode": 429, "body": json.dumps(
                {"error": "cupo diario de tokens agotado"})}
        if (huella_alpha and not tokens_alpha_disponibles(
                dynamodb, config["DYNAMODB_TABLE"], huella_alpha, config)):
            return {"statusCode": 429, "body": json.dumps(
                {"error": ALPHA_LIMITE_MENSAJE})}
        if (huella_alpha and not mensajes_alpha_disponibles(
                dynamodb, config["DYNAMODB_TABLE"], huella_alpha, config)):
            return {"statusCode": 429, "body": json.dumps(
                {"error": ALPHA_LIMITE_MENSAJE})}
        if not contador_quota(
                dynamodb, config["DYNAMODB_TABLE"], fecha_hoy,
                int(config.get("QUOTA_DIARIA", 200))):
            return {"statusCode": 429, "body": json.dumps(
                {"error": "cupo diario agotado"})}
        if (huella_alpha and not consumir_mensaje_alpha(
                dynamodb, config["DYNAMODB_TABLE"], huella_alpha, config)):
            liberar_cuota_global(
                dynamodb, config["DYNAMODB_TABLE"], fecha_hoy)
            return {"statusCode": 429, "body": json.dumps(
                {"error": ALPHA_LIMITE_MENSAJE})}
    bloque_usuario = ("<mensaje_usuario>"
                      f"{escapar_delimitadores(revision_entrada['mensaje'])}"
                      "</mensaje_usuario>")
    bloque_nombre = ""
    nombre_completo = " ".join(parte for parte in (nombre, apellido)
                               if parte)
    if nombre_completo:
        bloque_nombre = (" <nombre_usuario>"
                         f"{escapar_delimitadores(nombre_completo)}"
                         "</nombre_usuario>")
    contexto = bloque_contexto_plan(cuerpo.get("contexto_plan"))
    borrador = bloque_contexto_borrador(cuerpo.get("contexto_borrador"))
    conversacion_modelo = delimitar_historial(historial) + [{
        "role": "user",
        "content": bloque_usuario + bloque_nombre + contexto + borrador}]
    mensajes_modelo = (
        [{"role": "system", "content": INSTRUCCIONES}]
        + conversacion_modelo)
    if ilimitado:
        reserva_tokens = 0
    else:
        try:
            reserva_tokens = reservar_tokens(
                dynamodb, config["DYNAMODB_TABLE"], fecha_hoy, config,
                huella_alpha, estimar_tokens(mensajes_modelo, 1000))
        except Exception:
            _revertir_consumo_chat(
                dynamodb, config, fecha_hoy, huella_alpha)
            raise
        if reserva_tokens is None:
            _revertir_consumo_chat(
                dynamodb, config, fecha_hoy, huella_alpha)
            return {"statusCode": 429, "body": json.dumps(
                {"error": "cupo diario de tokens agotado"})}
    try:
        resultado_modelo = invocar_modelo(
            config, mensajes_modelo, devolver_uso=True)
    except Exception:
        if not ilimitado:
            _revertir_consumo_chat(
                dynamodb, config, fecha_hoy, huella_alpha, reserva_tokens)
        raise
    intervenido = False
    if isinstance(resultado_modelo, tuple) and len(resultado_modelo) == 3:
        texto, uso, intervenido = resultado_modelo
    elif isinstance(resultado_modelo, tuple):
        texto, uso = resultado_modelo
    else:
        texto, uso = resultado_modelo, None
    if not ilimitado:
        try:
            liquidar_tokens(
                dynamodb, config["DYNAMODB_TABLE"], fecha_hoy, config, uso,
                huella_alpha, reserva_tokens)
        except Exception:
            _revertir_consumo_chat(
                dynamodb, config, fecha_hoy, huella_alpha, reserva_tokens)
            raise
    sobre = extraer_json(texto or "")
    preferencia = ""
    if intervenido:
        respuesta = RESPUESTA_SEGURA
        trigger = None
    elif isinstance(sobre, dict) and isinstance(sobre.get("mensaje"), str):
        respuesta = sobre["mensaje"]
        trigger = (sobre.get("trigger")
                   if isinstance(sobre.get("trigger"), dict) else None)
        preferencia = validar_nota_redaccion(sobre.get("preferencia"))
    else:
        respuesta = texto or "No pude procesar tu mensaje, intenta de nuevo."
        trigger = None
    revision = None
    trigger_entregable = trigger
    if trigger is not None:
        resultado = validar(trigger)
        revision = {"estado": resultado["estado"]}
        if "motivo" in resultado:
            revision["motivo"] = resultado["motivo"]
        if "objetivo" in resultado:
            revision["objetivo"] = resultado["objetivo"]
        if "clamps" in resultado:
            revision["clamps"] = resultado["clamps"]
        if resultado["estado"] == "valido":
            revision["objetivos"] = resultado["objetivos"]
            revision["objetivo_solver"] = resultado["objetivo_solver"]
            revision["persona"] = resultado["persona"]
            revision["alergias"] = resultado["alergias"]
            revision["exclusiones"] = resultado["exclusiones"]
            revision["dias"] = resultado["dias"]
            revision["requerimientos"] = resultado["requerimientos"]
            revision["metas"] = {
                n: {**m, "valor_dia": m["valor_dia"]}
                for n, m in resultado["metas"].items()
            }
        else:
            trigger_entregable = None
            respuesta = (
                "Necesito completar datos validos para armar tu plan. "
                "Revisa lo que indicaste e intenta de nuevo.")
    if not validar_salida_mensaje(respuesta):
        print(json.dumps({"evento": "guardrail_salida_rechazo"}))
        respuesta = RESPUESTA_SEGURA
    mensajes_estado = historial + [
        {"role": "user", "content": bloque_usuario},
        {"role": "assistant", "content": respuesta},
    ]
    turnos = sum(1 for m in mensajes_estado if m["role"] == "user")
    return {"statusCode": 200, "body": json.dumps({
        "respuesta": respuesta,
        "trigger": trigger_entregable,
        "preferencia": preferencia,
        "revision": revision,
        "turnos": turnos,
        "estado": {"mensajes": mensajes_estado[-MAX_MENSAJES_EN_ESTADO:]},
    })}
