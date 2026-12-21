import json
import os
import time
from datetime import date

import boto3

from src.cache_planes import clave_plan, item_cache
from src.retrieval import cargar_recetario, filtrar_por_ingredientes
from src.solver import resolver
from src.validador_menu import validar_menu
from pathlib import Path

QUOTA_DIARIA = 200
INTENTOS_BEDROCK = 2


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


def hogar_a_requerimientos(miembros: list) -> dict:
    totales = {}
    for miembro in miembros:
        for nutriente, cantidad in miembro["requerimientos_diarios"].items():
            totales[nutriente] = totales.get(nutriente, 0.0) + float(cantidad)
    dias = float(miembros[0].get("dias", 7))
    return {n: round(v * dias, 2) for n, v in totales.items()}


def contador_quota(dynamodb, tabla_nombre, fecha) -> bool:
    tabla = dynamodb.Table(tabla_nombre)
    respuesta = tabla.update_item(
        Key={"pk": f"QUOTA#{fecha}", "fecha": fecha},
        UpdateExpression="ADD generados :uno",
        ExpressionAttributeValues={":uno": 1},
        ReturnValues="UPDATED_NEW",
    )
    return int(respuesta["Attributes"]["generados"]) <= QUOTA_DIARIA


def llamar_bedrock(config, prompt: str) -> dict | None:
    if not config.get("BEDROCK_MODEL_ID"):
        return None
    cliente = boto3.client("bedrock-runtime")
    respuesta = cliente.invoke_model(
        modelId=config["BEDROCK_MODEL_ID"],
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 2000,
            "messages": [{"role": "user", "content": prompt}],
        }),
    )
    return json.loads(respuesta["body"].read())


def handler(evento, contexto) -> dict:
    config = cargar_configuracion()
    cuerpo = json.loads(evento.get("body") or "{}")
    dynamodb = boto3.resource("dynamodb")
    fecha_hoy = date.today().isoformat()
    if not contador_quota(dynamodb, config["DYNAMODB_TABLE"], fecha_hoy):
        return {"statusCode": 429, "body": json.dumps(
            {"error": "quota diaria de planes agotada"})}

    requerimientos = hogar_a_requerimientos(cuerpo["hogar"])
    alergias = tuple(cuerpo.get("alergias", ()))
    version_precios = cuerpo.get("version_precios", fecha_hoy)
    clave = clave_plan(requerimientos, cuerpo["perfil"],
                       cuerpo.get("presupuesto"), alergias, version_precios)
    tabla = dynamodb.Table(config["DYNAMODB_TABLE"])
    cacheada = tabla.get_item(Key={"pk": f"CACHE#{clave}",
                                   "fecha": fecha_hoy}).get("Item")
    ahora = int(time.time())
    if cacheada and cacheada.get("expira_en", 0) > ahora:
        return {"statusCode": 200, "body": cacheada["canasta"]}

    canasta = resolver(
        cuerpo["alimentos"], requerimientos, cuerpo["perfil"],
        presupuesto=cuerpo.get("presupuesto"),
        alergias=alergias,
        margen_abarrote=float(cuerpo.get("margen_abarrote", 0)),
        escala_hogar=float(cuerpo.get("escala_hogar", 1)),
    )
    if not str(canasta["estado"]).startswith("optimo"):
        return {"statusCode": 200, "body": json.dumps(canasta)}

    recetas = filtrar_por_ingredientes(
        cargar_recetario(Path(config.get("RECETARIO_RUTA", "data/recetario.json"))),
        canasta["alimentos"],
    )
    menu = None
    for _ in range(INTENTOS_BEDROCK):
        crudo = llamar_bedrock(config, json.dumps({
            "instrucciones": (
                "Solo puedes usar los ingredientes y gramos de la canasta. "
                "No inventes cantidades, costos ni valores nutricionales. "
                "Devuelve JSON con dias, comidas e ingredientes en gramos."
            ),
            "canasta": canasta,
            "recetas": recetas[:10],
        }))
        if crudo is None:
            break
        menu = crudo
        revision = validar_menu(menu, canasta, recetas[:10])
        if revision["valido"]:
            break
        menu = None
    if menu is None:
        canasta["menu"] = {
            "nota": "plan sin narrativa: los intentos de redaccion no pasaron la validacion",
            "recetas_sugeridas": [r["nombre"] for r in recetas[:10]],
        }
    else:
        canasta["menu"] = menu

    tabla.put_item(Item=item_cache(clave, canasta))
    return {"statusCode": 200, "body": json.dumps(canasta)}
