import json
import os
import time
from datetime import date

import boto3

from src.cache_planes import clave_plan, item_cache
from src.retrieval import cargar_recetario, filtrar_por_ingredientes
from src.solver import resolver
from src.validador_menu import validar_menu

QUOTA_DIARIA = 200
INTENTOS_BEDROCK = 2
GRUPOS_ETARIOS = ("adulto_varon_30_59", "adulto_mujer_30_49",
                  "nino_varon_7", "nina_mujer_5")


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


def mapear_miembro(edad: int, sexo: str) -> str:
    if edad >= 18:
        return "adulto_varon_30_59" if sexo == "varon" else "adulto_mujer_30_49"
    return "nino_varon_7" if sexo == "varon" else "nina_mujer_5"


def requerimientos_del_hogar(dynamodb, tabla_nombre, hogar: list) -> dict:
    tabla = dynamodb.Table(tabla_nombre)
    totales = {}
    for miembro in hogar:
        grupo = mapear_miembro(int(miembro["edad"]), miembro["sexo"])
        respuesta = tabla.query(
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": f"REQ#{grupo}"},
        )
        for item in respuesta.get("Items", []):
            nutriente = item["nutriente"]
            totales[nutriente] = (
                totales.get(nutriente, 0.0) + float(item["cantidad_diaria"])
            )
    dias = int(hogar[0].get("dias", 7))
    return {n: round(v * dias, 2) for n, v in totales.items()}


def construir_alimentos(dynamodb, tabla_nombre, catalogo: list, tabla=None) -> tuple:
    if tabla is None:
        tabla = dynamodb.Table(tabla_nombre)
    alimentos = []
    excluidos = []
    for entrada in catalogo:
        respuesta = tabla.query(
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": f"PRICE#{entrada['nombre']}"},
            ScanIndexForward=False,
            Limit=1,
        )
        items = respuesta.get("Items", [])
        if not items:
            excluidos.append((entrada["nombre"], "sin precio en DynamoDB"))
            continue
        precio_min = items[0].get("precio_min")
        if precio_min is None or float(precio_min) <= 0:
            excluidos.append((entrada["nombre"], "precio ausente o invalido"))
            continue
        if any(entrada["nutrientes"].get(n) is None
               for n in ("kcal", "proteina", "grasa", "carbohidrato",
                         "hierro", "calcio", "vitamina_a", "vitamina_c")):
            excluidos.append((entrada["nombre"], "composicion incompleta"))
            continue
        alimentos.append({
            "id": entrada["id"],
            "nombre": entrada["nombre"],
            "grupo": entrada["grupo"],
            "precio_por_gramo": round(float(precio_min) / 1000.0, 5),
            "desperdicio": float(entrada.get("desperdicio") or 0.0),
            "m_gramos": float(entrada.get("porcion_minima_g") or 50.0),
            "M_gramos": float(entrada.get("porcion_maxima_g") or 3500.0),
            "nutrientes": {n: (float(v) if v is not None else None)
                           for n, v in entrada["nutrientes"].items()},
        })
    return alimentos, excluidos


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

    catalogo = json.loads((
        Path(__file__).resolve().parents[1] / "data" / "catalogo_nutricional.json"
    ).read_text(encoding="utf-8"))
    requerimientos = requerimientos_del_hogar(
        dynamodb, config["DYNAMODB_TABLE"], cuerpo["hogar"])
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

    alimentos, excluidos = construir_alimentos(
        dynamodb, config["DYNAMODB_TABLE"], catalogo["alimentos"])
    canasta = resolver(
        alimentos, requerimientos, cuerpo["perfil"],
        presupuesto=cuerpo.get("presupuesto"),
        alergias=alergias,
        margen_abarrote=float(cuerpo.get("margen_abarrote", 0)),
        escala_hogar=float(cuerpo.get("escala_hogar", 1)),
    )
    if not str(canasta["estado"]).startswith("optimo"):
        canasta["excluidos"] = [e[0] for e in excluidos]
        return {"statusCode": 200, "body": json.dumps(canasta)}

    recetas = filtrar_por_ingredientes(
        cargar_recetario(
            Path(__file__).resolve().parents[1] / "data" / "recetario.json"),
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
        canasta["excluidos"] = [e[0] for e in excluidos]
    else:
        canasta["menu"] = menu

    tabla.put_item(Item=item_cache(clave, canasta))
    return {"statusCode": 200, "body": json.dumps(canasta)}
