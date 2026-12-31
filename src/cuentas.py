import itertools
import json
import uuid
from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key

from src.guardrails import normalizar_entrada, validar_nota_redaccion
from src.validador_trigger import validar

NOMBRE_MAX = 60
PLANES_MAX = 20
CLAVES_PERSONA = ("edad", "sexo", "peso_kg", "estatura_cm", "actividad")
_SECUENCIA_PLAN = itertools.count()


def reclamaciones(evento) -> dict:
    if not isinstance(evento, dict):
        return {}
    contexto = evento.get("requestContext")
    if not isinstance(contexto, dict):
        return {}
    autorizador = contexto.get("authorizer")
    if not isinstance(autorizador, dict):
        return {}
    jwt = autorizador.get("jwt")
    if not isinstance(jwt, dict):
        return {}
    claims = jwt.get("claims")
    return claims if isinstance(claims, dict) else {}


def sub_de_evento(evento) -> str | None:
    sub = reclamaciones(evento).get("sub")
    if isinstance(sub, str) and sub.strip():
        return sub.strip()
    return None


def ruta_de_evento(evento) -> str:
    if isinstance(evento, dict):
        ruta = evento.get("routeKey")
        if isinstance(ruta, str) and ruta:
            return ruta
    return "POST /planes"


def es_ruta_cuenta(evento) -> bool:
    return "/cuenta/" in ruta_de_evento(evento)


def limpiar_nombre(valor) -> str:
    if not isinstance(valor, str):
        return ""
    return " ".join(normalizar_entrada(valor).split())[:NOMBRE_MAX]


def validar_perfil(entrada) -> dict:
    if not isinstance(entrada, dict):
        return {"estado": "invalido", "motivo": "perfil invalido"}
    persona = entrada.get("persona")
    if not isinstance(persona, dict):
        return {"estado": "invalido", "motivo": "persona requerida"}
    alergias = entrada.get("alergias")
    exclusiones = entrada.get("exclusiones")
    revision = validar({
        "persona": persona,
        "objetivo": {"tipo": "min_costo"},
        "alergias": [] if alergias is None else alergias,
        "exclusiones": [] if exclusiones is None else exclusiones,
        "dias": entrada.get("dias", 7),
    })
    if revision.get("estado") != "valido":
        return revision
    perfil = {
        "persona": {
            campo: revision["persona"][campo] for campo in CLAVES_PERSONA
        },
        "alergias": revision["alergias"],
        "exclusiones": revision["exclusiones"],
        "dias": revision["dias"],
        "nota_menu": validar_nota_redaccion(entrada.get("nota_menu")),
        "nombre": limpiar_nombre(entrada.get("nombre")),
    }
    return {"estado": "valido", "perfil": perfil}


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def guardar_perfil(tabla, sub: str, perfil: dict) -> dict:
    actualizado_en = _ahora_iso()
    tabla.put_item(Item={
        "pk": f"USER#{sub}",
        "fecha": "actual",
        "perfil_json": json.dumps(perfil, ensure_ascii=False),
        "actualizado_en": actualizado_en,
    })
    return {**perfil, "actualizado_en": actualizado_en}


def leer_perfil(tabla, sub: str) -> dict | None:
    item = tabla.get_item(
        Key={"pk": f"USER#{sub}", "fecha": "actual"}).get("Item")
    if not isinstance(item, dict):
        return None
    try:
        perfil = json.loads(item.get("perfil_json") or "{}")
    except (TypeError, ValueError):
        return None
    if not isinstance(perfil, dict) or not isinstance(
            perfil.get("persona"), dict):
        return None
    perfil["actualizado_en"] = item.get("actualizado_en")
    return perfil


def resumen_plan(plan: dict) -> dict:
    alimentos = []
    for alimento in plan.get("alimentos") or []:
        if isinstance(alimento, dict) and isinstance(
                alimento.get("nombre"), str):
            alimentos.append({
                "nombre": alimento["nombre"],
                "gramos": alimento.get("gramos"),
            })
    objetivos = plan.get("objetivos")
    if not isinstance(objetivos, list) or not objetivos:
        objetivo = plan.get("objetivo")
        objetivos = [objetivo] if objetivo else []
    return {
        "estado": plan.get("estado"),
        "objetivo": plan.get("objetivo"),
        "objetivos": objetivos,
        "dias": plan.get("dias"),
        "base_peso": plan.get("base_peso", "crudo"),
        "costo_alimentos": plan.get("costo_alimentos"),
        "costo_total": plan.get("costo_total"),
        "margen_abarrote": plan.get("margen_abarrote"),
        "alimentos": alimentos,
    }


def guardar_plan(tabla, sub: str, plan: dict,
                 nota_redaccion: str = "",
                 trigger: dict | None = None) -> dict:
    creado_en = _ahora_iso()
    plan_id = (f"{creado_en}#{next(_SECUENCIA_PLAN):06d}"
               f"#{uuid.uuid4().hex[:8]}")
    resumen = {
        "plan_id": plan_id,
        "creado_en": creado_en,
        **resumen_plan(plan),
    }
    item = {
        "pk": f"PLAN#{sub}",
        "fecha": plan_id,
        "resumen_json": json.dumps(resumen, ensure_ascii=False),
        "creado_en": creado_en,
        "plan_json": json.dumps(plan, ensure_ascii=False),
    }
    if nota_redaccion:
        item["nota_redaccion"] = nota_redaccion
    if isinstance(trigger, dict) and trigger:
        item["trigger_json"] = json.dumps(trigger, ensure_ascii=False)
    tabla.put_item(Item=item)
    return resumen


def listar_planes(tabla, sub: str, limite: int = PLANES_MAX) -> list:
    respuesta = tabla.query(
        KeyConditionExpression=Key("pk").eq(f"PLAN#{sub}"),
        ScanIndexForward=False,
        Limit=limite,
    )
    planes = []
    for item in respuesta.get("Items", []):
        try:
            resumen = json.loads(item.get("resumen_json") or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(resumen, dict):
            resumen["disponible"] = isinstance(item.get("plan_json"), str)
            planes.append(resumen)
    return planes


def leer_plan(tabla, sub: str, plan_id: str) -> dict | None:
    if (not isinstance(plan_id, str) or not plan_id.strip()
            or len(plan_id) > 200):
        return None
    item = tabla.get_item(
        Key={"pk": f"PLAN#{sub}", "fecha": plan_id}).get("Item")
    if not isinstance(item, dict):
        return None
    try:
        plan = json.loads(item.get("plan_json") or "null")
    except (TypeError, ValueError):
        return None
    if not isinstance(plan, dict):
        return None
    trigger = None
    try:
        cargado = json.loads(item.get("trigger_json") or "null")
        if isinstance(cargado, dict):
            trigger = cargado
    except (TypeError, ValueError):
        trigger = None
    return {
        "plan": plan,
        "nota_redaccion": item.get("nota_redaccion") or "",
        "trigger": trigger,
    }


def eliminar_cuenta(tabla, sub: str) -> int:
    tabla.delete_item(Key={"pk": f"USER#{sub}", "fecha": "actual"})
    eliminados = 0
    consulta = {"KeyConditionExpression": Key("pk").eq(f"PLAN#{sub}")}
    while True:
        respuesta = tabla.query(**consulta)
        for item in respuesta.get("Items", []):
            tabla.delete_item(
                Key={"pk": item["pk"], "fecha": item["fecha"]})
            eliminados += 1
        ultima = respuesta.get("LastEvaluatedKey")
        if not ultima:
            break
        consulta["ExclusiveStartKey"] = ultima
    return eliminados
