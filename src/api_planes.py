import hashlib
import json
import math
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import boto3
from botocore.config import Config
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from src.cache_planes import (
    FACTOR_BUCKET,
    banda_segura,
    bucket,
    bucket_meta_segura,
    bucket_requerimiento,
    paso_requerimiento,
    clave_plan,
    expandir_alergia,
    grupos_alergia,
    item_cache,
)
from src.chat_intake import extraer_json, extraer_texto
from src.cuentas import (
    guardar_perfil,
    guardar_plan,
    leer_perfil,
    leer_plan,
    listar_planes,
    ruta_de_evento,
    sub_de_evento,
    validar_perfil,
)
from src.guardrails import validar_nota_redaccion
from src.quota import (
    ALPHA_LIMITE_MENSAJE,
    cargar_configuracion,
    consumir_mensaje_alpha,
    contador_quota,
    devolver_mensaje_alpha,
    estimar_tokens,
    extraer_uso_tokens,
    liberar_cuota_global,
    liberar_reserva_tokens,
    liquidar_tokens,
    mensajes_alpha_disponibles,
    reservar_tokens,
    tokens_alpha_disponibles,
    tokens_globales_disponibles,
    verificar_codigo_alpha,
)
from src.requerimientos import KCAL_POR_GRASA
from src.requerimientos import (
    cargar_configuracion as cargar_configuracion_nutricional,
)
from src.prompts import MENU_SISTEMA, PROMPTS_VERSION
from src.reparto_comidas import menu_determinista, repartir_comidas
from src.retrieval import cargar_recetario, filtrar_por_ingredientes
from src.solver import (
    MICRONUTRIENTES,
    MGA_DELTA_DEFAULT,
    MGA_K_DEFAULT,
    cargar_ranuras,
    ranuras_del_catalogo,
    resolver_alternativas,
)
from src.validador_menu import normalizar_nombre, validar_menu
from src.validador_trigger import validar

INTENTOS_BEDROCK = 1
MAX_TOKENS_MENU = 5000
LIMITE_SEGUNDOS_MENU = 18
VERSION_PLAN = "2026-12-30-fuentes-max-proteina"
GRUPOS_PROTEICOS = ("Carnes y pescados", "Lacteos y huevos", "Legumbres")
FUENTES_MAX_PROTEINA = ("Pechuga de pollo", "Pechuga de pavo", "Huevos")
DIAS_HISTORIA_DEFAULT = 7
DIAS_HISTORIA_MAX = 365
TAMANO_LOTE_DYNAMO = 100
REINTENTOS_LOTE_DYNAMO = 5
ESPERA_REINTENTO_BASE = 0.05
INSTRUCCIONES_MENU = MENU_SISTEMA


def hoy_utc() -> date:
    return datetime.now(timezone.utc).date()


def resolver_ruta_datos(nombre: str, base: Path | None = None) -> Path:
    origen = Path(base) if base is not None else Path(__file__).resolve().parent
    for candidata in (origen / "data" / nombre,
                      origen.parent / "data" / nombre):
        if candidata.is_file():
            return candidata
    return origen / "data" / nombre


def recetario_ambiente(config: dict) -> list:
    bucket_recetario = config.get("RECETARIO_BUCKET")
    if bucket_recetario:
        cuerpo = boto3.client("s3").get_object(
            Bucket=bucket_recetario, Key="recetario.json")["Body"].read()
        datos = json.loads(cuerpo)
        return datos["recetas"] if isinstance(datos, dict) else datos
    return cargar_recetario(resolver_ruta_datos("recetario.json"))


def derivar_pisos_y_techos(requerimientos_dia: dict, config: dict,
                           dias: int, peso_kg: float | None = None,
                           holgura_proteina_g_dia: float = 0.0) -> tuple:
    pisos = {
        "carbohidrato": config["carbohidrato_piso_g_dia"] * dias,
        "grasa": (config["grasa_pct_energia_min"]
                  * requerimientos_dia["kcal"] * dias / KCAL_POR_GRASA),
    }
    if requerimientos_dia.get("kcal") is not None:
        deficit = float(config.get("deficit_maximo_pct", 0.2))
        pisos["kcal"] = requerimientos_dia["kcal"] * (1.0 - deficit) * dias
    techos = {n: v * dias for n, v in config["limites_superiores"].items()}
    techos["grasa"] = (config.get("grasa_pct_energia_max", 0.35)
                        * requerimientos_dia["kcal"] * dias / KCAL_POR_GRASA)
    basal = config.get("proteina_basal_g_por_kg", 0.8)
    if peso_kg is None and basal and requerimientos_dia.get("proteina"):
        proteina_minima = max(
            0.0, requerimientos_dia["proteina"] - holgura_proteina_g_dia)
        peso_kg = proteina_minima / basal
    if peso_kg:
        techos["proteina"] = (
            peso_kg * config.get("proteina_meta_g_por_kg_max", 2.2) * dias)
    return pisos, techos


def _deserializar_item(item: dict) -> dict:
    if not isinstance(item, dict):
        return {}
    if not isinstance(item.get("pk"), dict):
        return item
    deserializador = TypeDeserializer()
    return {k: deserializador.deserialize(v) for k, v in item.items()}


def _serializar_clave(clave: dict) -> dict:
    serializador = TypeSerializer()
    return {k: serializador.serialize(v) for k, v in clave.items()}


def _batch_get_items(tabla, claves: list):
    cliente = getattr(getattr(tabla, "meta", None), "client", None)
    nombre = getattr(tabla, "name", None)
    if cliente is None or not nombre:
        return None
    salida = {}
    for inicio in range(0, len(claves), TAMANO_LOTE_DYNAMO):
        pendientes = claves[inicio:inicio + TAMANO_LOTE_DYNAMO]
        intento = 0
        while pendientes and intento < REINTENTOS_LOTE_DYNAMO:
            respuesta = cliente.batch_get_item(RequestItems={
                nombre: {"Keys": [_serializar_clave(c) for c in pendientes]}})
            for item in respuesta.get("Responses", {}).get(nombre, []):
                alto = _deserializar_item(item)
                if alto.get("pk"):
                    salida[alto["pk"]] = alto
            pendientes = [
                _deserializar_item(clave)
                for clave in (respuesta.get("UnprocessedKeys", {})
                              .get(nombre, {}).get("Keys", []))
            ]
            if pendientes and intento + 1 < REINTENTOS_LOTE_DYNAMO:
                time.sleep(ESPERA_REINTENTO_BASE * (2 ** intento))
            intento += 1
        if pendientes:
            raise RuntimeError("lote_dynamodb_incompleto")
    return salida


def _ultimos_items(tabla, claves: list) -> list:
    if not claves:
        return []
    if len(claves) == 1:
        return [_ultimo_item(tabla, claves[0])]
    with ThreadPoolExecutor(max_workers=min(8, len(claves))) as ejecutor:
        return list(ejecutor.map(
            lambda clave: _ultimo_item(tabla, clave), claves))


def _leer_precios_lote(tabla, claves: list) -> list:
    if not claves:
        return []
    try:
        resultado = _batch_get_items(
            tabla, [{"pk": clave, "fecha": "actual"} for clave in claves])
    except Exception:
        print(json.dumps({"evento": "precios_lote_incompleto",
                          "claves": len(claves)}))
        resultado = None
    if resultado is None:
        return _ultimos_items(tabla, claves)
    salida = []
    faltantes = []
    for indice, clave in enumerate(claves):
        item = resultado.get(clave)
        salida.append(item)
        if not item:
            faltantes.append((indice, clave))
    if faltantes:
        recuperados = _ultimos_items(
            tabla, [clave for _, clave in faltantes])
        for (indice, _), item in zip(faltantes, recuperados):
            salida[indice] = item
    return salida


def _fecha_precio_item(item) -> str:
    if not isinstance(item, dict):
        return ""
    if item.get("fecha_precio"):
        return str(item["fecha_precio"])[:10]
    fecha = item.get("fecha")
    if fecha and fecha != "actual":
        return str(fecha)[:10]
    return ""


def construir_alimentos(dynamodb, tabla_nombre, catalogo: list, tabla=None) -> tuple:
    if tabla is None:
        tabla = dynamodb.Table(tabla_nombre)
    alimentos = []
    excluidos = []
    edades = []
    hoy = hoy_utc()
    claves = [f"PRICE#{entrada['nombre']}" for entrada in catalogo]
    items_por_clave = dict(zip(claves, _leer_precios_lote(tabla, claves)))
    for entrada in catalogo:
        item = items_por_clave.get(f"PRICE#{entrada['nombre']}")
        if not item:
            excluidos.append((entrada["nombre"], "sin precio en DynamoDB"))
            continue
        precio_min = _decimal(item.get("precio_min"))
        if precio_min is None or precio_min <= 0:
            excluidos.append((entrada["nombre"], "precio ausente o invalido"))
            continue
        unidad = str(item.get("unidad") or "kg")
        if unidad == "L":
            excluidos.append((entrada["nombre"],
                              "precio por litro no convertible a gramos"))
            continue
        if unidad != "kg":
            excluidos.append((entrada["nombre"], "unidad de precio invalida"))
            continue
        if any(entrada["nutrientes"].get(n) is None
               for n in ("kcal", "proteina", "grasa", "carbohidrato",
                         "hierro", "calcio", "vitamina_a", "vitamina_c")):
            excluidos.append((entrada["nombre"], "composicion incompleta"))
            continue
        fecha_item = _fecha_precio_item(item)
        fecha_dato = _fecha_valida(fecha_item)
        edad_precio = None
        if fecha_dato:
            edad_precio = (hoy - fecha_dato).days
            edades.append(edad_precio)
        else:
            fecha_item = ""
        alimentos.append({
            "id": entrada["id"],
            "nombre": entrada["nombre"],
            "grupo": entrada["grupo"],
            "precio_por_gramo": round(precio_min / 1000.0, 5),
            "precio_kg": round(precio_min, 2),
            "fuente": str(item.get("fuente") or ""),
            "unidad_precio": "kg",
            "desperdicio": float(entrada.get("desperdicio") or 0.0),
            "m_gramos": float(entrada.get("porcion_minima_g") or 50.0),
            "M_gramos": float(entrada.get("porcion_maxima_g") or 3500.0),
            "nutrientes": {n: (float(v) if v is not None else None)
                           for n, v in entrada["nutrientes"].items()},
            "fecha_precio": fecha_item or None,
            "edad_precio": edad_precio,
        })
    edad = max(edades) if edades else None
    return alimentos, excluidos, edad


def normalizar_texto(texto: str) -> str:
    separado = unicodedata.normalize("NFKD", str(texto or ""))
    sin_tildes = "".join(c for c in separado if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _contiene_termino(texto: str, termino: str) -> bool:
    if not texto or not termino:
        return False
    return bool(re.search(
        r"(?<![a-z0-9])" + re.escape(termino) + r"(?:s|es)?(?![a-z0-9])",
        texto))


def ids_excluidos(alimentos: list, alergias: tuple, exclusiones: tuple) -> tuple:
    alergias_texto = sorted({
        termino for a in alergias for termino in expandir_alergia(a)
    })
    alergias_grupo = sorted({
        termino for a in alergias for termino in grupos_alergia(a)
    })
    exclusiones_texto = sorted({
        termino for e in exclusiones for termino in expandir_alergia(e)
    })
    exclusiones_grupo = sorted({
        termino for e in exclusiones for termino in grupos_alergia(e)
    })
    ids = set()
    for a in alimentos:
        nombre = normalizar_texto(a["nombre"])
        grupo = normalizar_texto(a["grupo"])
        if any(_contiene_termino(nombre, t)
               or _contiene_termino(grupo, t) for t in alergias_grupo):
            ids.add(a["id"])
        if any(_contiene_termino(nombre, t) for t in alergias_texto):
            ids.add(a["id"])
        if any(_contiene_termino(nombre, t) for t in exclusiones_texto):
            ids.add(a["id"])
        if any(_contiene_termino(nombre, t)
               or _contiene_termino(grupo, t) for t in exclusiones_grupo):
            ids.add(a["id"])
    return tuple(sorted(ids))


def filtrar_para_max_proteina(alimentos: list, ranuras: list) -> tuple:
    permitidos = {
        alimento.get("nombre")
        for alimento in alimentos
        if (alimento.get("grupo") not in GRUPOS_PROTEICOS
            or alimento.get("nombre") in FUENTES_MAX_PROTEINA)
    }
    filtrados = [
        alimento for alimento in alimentos
        if alimento.get("nombre") in permitidos
    ]
    ranuras_filtradas = []
    for ranura in ranuras or []:
        candidatos = [
            candidato for candidato in ranura.get("candidatos", [])
            if candidato in permitidos
        ]
        if candidatos:
            efectiva = dict(ranura)
            efectiva["candidatos"] = candidatos
            ranuras_filtradas.append(efectiva)
    return filtrados, ranuras_filtradas


def requerimientos_semanales(requerimientos_dia: dict, dias: int) -> dict:
    return {n: round(v * dias, 2) for n, v in requerimientos_dia.items()}


def metas_semanales(metas_dia: dict, dias: int) -> dict:
    return {n: (m["operador"], round(m["valor_dia"] * dias, 2))
            for n, m in metas_dia.items()}


def llamar_bedrock(config: dict, mensajes: list, devolver_uso: bool = False,
                   tiempo_restante: float | None = None):
    if not config.get("BEDROCK_MODEL_ID"):
        return (None, {"input_tokens": 0, "output_tokens": 0}) if devolver_uso else None
    lectura = LIMITE_SEGUNDOS_MENU
    if tiempo_restante is not None:
        lectura = max(1.0, min(LIMITE_SEGUNDOS_MENU, tiempo_restante))
    cliente = boto3.client(
        "bedrock-runtime",
        config=Config(connect_timeout=5, read_timeout=lectura,
                      retries={"max_attempts": 0}),
    )
    parametros = {
        "modelId": config["BEDROCK_MODEL_ID"],
        "body": json.dumps({"messages": mensajes,
                            "max_tokens": MAX_TOKENS_MENU,
                            "reasoning_effort": "low"}),
    }
    if config.get("GUARDRAIL_ID") and config.get("GUARDRAIL_VERSION"):
        parametros["guardrailIdentifier"] = config["GUARDRAIL_ID"]
        parametros["guardrailVersion"] = config["GUARDRAIL_VERSION"]
    try:
        respuesta = cliente.invoke_model(**parametros)
        crudo = json.loads(respuesta["body"].read())
    except Exception as error:
        print(json.dumps({"evento": "bedrock_error",
                          "rol": "narrativa",
                          "tipo": type(error).__name__}))
        uso = {"input_tokens": 0, "output_tokens": 0}
        return (None, uso) if devolver_uso else None
    uso = extraer_uso_tokens(crudo)
    if crudo.get("amazon-bedrock-guardrailAction") == "INTERVENED":
        print(json.dumps({"evento": "guardrail_rechazo",
                          "motivo": "bedrock_intervencion",
                          "rol": "narrativa"}))
        return (None, uso) if devolver_uso else None
    texto = extraer_texto(crudo)
    return (texto, uso) if devolver_uso else texto


def escala_temporal(dias: int) -> float:
    return dias / 7.0


def _mensajes_menu(canasta: dict, recetas: list, nota_redaccion: str,
                   reparto: list | None = None) -> list:
    preferencias = ""
    if nota_redaccion.strip():
        preferencias = ("<preferencia_usuario>"
                        + nota_redaccion.strip()
                        + "</preferencia_usuario>")
    dias = int(canasta.get("dias") or 7)
    if reparto is None:
        reparto = repartir_comidas(canasta, nota_redaccion=nota_redaccion)
    return [
        {"role": "system", "content": INSTRUCCIONES_MENU.format(dias=dias)},
        {"role": "user", "content": json.dumps({
            "prioridad_preferencia": "alta",
            "preferencia": preferencias,
            "reparto_comidas": reparto,
            "dias_plan": dias,
            "recetas": recetas[:10]})},
    ]


def _normalizar_menu(menu: dict, canasta: dict) -> dict:
    disponibles = {}
    compactos = {}
    for alimento in canasta.get("alimentos", []):
        nombre = alimento.get("nombre")
        if not isinstance(nombre, str):
            continue
        normalizado = normalizar_nombre(nombre)
        disponibles[normalizado] = nombre
        compactos[re.sub(r"[^a-z0-9]", "", normalizado)] = nombre
    for dia in menu.get("dias", []) if isinstance(menu, dict) else []:
        if not isinstance(dia, dict):
            continue
        for comida in dia.get("comidas", []) if isinstance(
                dia.get("comidas"), list) else []:
            if not isinstance(comida, dict) or not isinstance(
                    comida.get("ingredientes"), dict):
                continue
            normalizados = {}
            for ingrediente, gramos in comida["ingredientes"].items():
                normalizado = normalizar_nombre(ingrediente)
                nombre = disponibles.get(normalizado)
                if nombre is None:
                    compacto = re.sub(r"[^a-z0-9]", "", normalizado)
                    nombre = compactos.get(compacto, ingrediente)
                normalizados[nombre] = normalizados.get(nombre, 0) + gramos
            comida["ingredientes"] = normalizados
    return menu


def redactar_menu(config: dict, canasta: dict, recetas: list,
                  nota_redaccion: str = "",
                  on_uso=None, limite_segundos: float = LIMITE_SEGUNDOS_MENU
                  ) -> dict | None:
    inicio = time.monotonic()
    reparto = repartir_comidas(canasta, nota_redaccion=nota_redaccion)
    for intento in range(1, INTENTOS_BEDROCK + 1):
        restante = limite_segundos - (time.monotonic() - inicio)
        if restante <= 2.0:
            break
        mensajes = _mensajes_menu(canasta, recetas, nota_redaccion, reparto)
        inicio_intento = time.monotonic()
        try:
            if on_uso is None:
                texto = llamar_bedrock(
                    config, mensajes, tiempo_restante=restante)
            else:
                resultado = llamar_bedrock(
                    config, mensajes, devolver_uso=True,
                    tiempo_restante=restante)
                if isinstance(resultado, tuple):
                    texto, uso = resultado
                else:
                    texto, uso = resultado, None
                on_uso(uso)
        except Exception as error:
            print(json.dumps({"evento": "bedrock_error",
                              "rol": "narrativa",
                              "tipo": type(error).__name__}))
            break
        duracion = round(time.monotonic() - inicio_intento, 2)
        if texto is None:
            print(json.dumps({"evento": "narrativa_sin_texto",
                              "intento": intento,
                              "duracion_s": duracion}))
            break
        menu = extraer_json(texto)
        if menu is None:
            print(json.dumps({"evento": "narrativa_json_invalido",
                              "intento": intento,
                              "duracion_s": duracion}))
            continue
        menu = _normalizar_menu(menu, canasta)
        dias_plan = max(1, int(canasta.get("dias") or 7))
        plantilla = menu.get("dias") if isinstance(menu, dict) else None
        candidatos = []
        if isinstance(plantilla, list) and plantilla:
            if len(plantilla) == dias_plan:
                candidatos.append(menu)
            repetido = dict(menu)
            repetido["dias"] = [
                json.loads(json.dumps(plantilla[0]))
                for _ in range(dias_plan)
            ]
            if not candidatos or repetido != menu:
                candidatos.append(repetido)
        else:
            candidatos.append(menu)
        validacion = None
        for candidato in candidatos:
            validacion = validar_menu(
                candidato, canasta, recetas[:10], reparto=reparto,
                nota_redaccion=nota_redaccion)
            if validacion["valido"]:
                print(json.dumps({"evento": "narrativa_intento",
                                  "intento": intento,
                                  "duracion_s": duracion,
                                  "valido": True,
                                  "problemas": []}))
                return candidato
        print(json.dumps({"evento": "narrativa_intento",
                          "intento": intento,
                          "duracion_s": duracion,
                          "valido": False,
                          "problemas": (validacion or {}).get(
                              "problemas", [])[:5]}))
        if time.monotonic() - inicio >= limite_segundos:
            break
    return None


def handler(evento, contexto) -> dict:
    ruta = ruta_de_evento(evento)
    if ruta == "GET /precios":
        return precios(evento, contexto)
    if ruta == "GET /historia":
        return historia(evento, contexto)
    if ruta == "GET /cuenta/perfil":
        return leer_perfil_cuenta(evento)
    if ruta == "PUT /cuenta/perfil":
        return guardar_perfil_cuenta(evento)
    if ruta == "GET /cuenta/planes":
        return historial_cuenta(evento)
    if ruta == "POST /cuenta/planes":
        return plan(evento, contexto)
    if ruta == "POST /planes":
        return plan(evento, contexto)
    return respuesta_invalida("ruta no encontrada")


def _respuesta_sin_sesion() -> dict:
    return {"statusCode": 401, "body": json.dumps(
        {"error": "autenticacion requerida"})}


def _tabla_serving() -> tuple:
    config = cargar_configuracion()
    dynamodb = boto3.resource("dynamodb")
    return dynamodb.Table(config["DYNAMODB_TABLE"])


def leer_perfil_cuenta(evento) -> dict:
    sub = sub_de_evento(evento)
    if not sub:
        return _respuesta_sin_sesion()
    try:
        tabla = _tabla_serving()
        return {"statusCode": 200, "body": json.dumps(
            {"perfil": leer_perfil(tabla, sub)})}
    except Exception:
        return {"statusCode": 500, "body": json.dumps(
            {"error": "no fue posible leer el perfil"})}


def guardar_perfil_cuenta(evento) -> dict:
    sub = sub_de_evento(evento)
    if not sub:
        return _respuesta_sin_sesion()
    cuerpo = leer_cuerpo(evento)
    if cuerpo is None:
        return respuesta_invalida("cuerpo invalido")
    revision = validar_perfil(cuerpo)
    if revision.get("estado") != "valido":
        return {"statusCode": 400, "body": json.dumps(revision)}
    try:
        tabla = _tabla_serving()
        guardado = guardar_perfil(tabla, sub, revision["perfil"])
        return {"statusCode": 200, "body": json.dumps(
            {"perfil": guardado})}
    except Exception:
        return {"statusCode": 500, "body": json.dumps(
            {"error": "no fue posible guardar el perfil"})}


def historial_cuenta(evento) -> dict:
    sub = sub_de_evento(evento)
    if not sub:
        return _respuesta_sin_sesion()
    try:
        tabla = _tabla_serving()
        parametros = evento.get("queryStringParameters") or {}
        plan_id = str(parametros.get("plan_id") or "").strip()
        if plan_id:
            detalle = leer_plan(tabla, sub, plan_id)
            if detalle is None:
                return {"statusCode": 404, "body": json.dumps(
                    {"error": "plan no encontrado"})}
            return {"statusCode": 200, "body": json.dumps(detalle)}
        return {"statusCode": 200, "body": json.dumps(
            {"planes": listar_planes(tabla, sub)})}
    except Exception:
        return {"statusCode": 500, "body": json.dumps(
            {"error": "no fue posible leer el historial"})}


def precios(evento, contexto) -> dict:
    config = cargar_configuracion()
    dynamodb = boto3.resource("dynamodb")
    return {
        "statusCode": 200,
        "body": json.dumps(listar_precios(dynamodb, config["DYNAMODB_TABLE"])),
    }


def historia(evento, contexto) -> dict:
    parametros = evento.get("queryStringParameters") or {}
    alimento = str(parametros.get("alimento") or "").strip()
    if not alimento:
        return {"statusCode": 400, "body": json.dumps(
            {"error": "alimento requerido"})}
    nombres = {a["nombre"] for a in cargar_catalogo_alimentos()}
    if (len(alimento.encode("utf-8")) > 200
            or alimento not in nombres):
        return {"statusCode": 400, "body": json.dumps(
            {"error": "alimento invalido"})}
    try:
        dias = int(parametros.get("dias", DIAS_HISTORIA_DEFAULT))
    except (TypeError, ValueError):
        return {"statusCode": 400, "body": json.dumps(
            {"error": "dias no numerico"})}
    if dias < 1 or dias > DIAS_HISTORIA_MAX:
        return {"statusCode": 400, "body": json.dumps(
            {"error": "dias fuera del rango 1-365"})}
    config = cargar_configuracion()
    dynamodb = boto3.resource("dynamodb")
    serie = leer_historia(dynamodb, config["DYNAMODB_TABLE"], alimento, dias)
    return {"statusCode": 200, "body": json.dumps(serie)}


def leer_historia(dynamodb, tabla_nombre: str, alimento: str, dias: int,
                  hoy: date | None = None) -> dict:
    tabla = dynamodb.Table(tabla_nombre)
    hasta = hoy or hoy_utc()
    desde = hasta - timedelta(days=max(0, dias - 1))
    puntos = []
    consulta = {
        "KeyConditionExpression": (
            Key("pk").eq(f"HIST#{alimento}")
            & Key("fecha").between(desde.isoformat(), hasta.isoformat())
        ),
    }
    while True:
        respuesta = tabla.query(**consulta)
        for item in respuesta.get("Items", []):
            fecha = item.get("fecha")
            if not fecha:
                continue
            puntos.append({
                "fecha": fecha,
                "precio_min": _decimal(item.get("precio_min")),
                "precio_max": _decimal(item.get("precio_max")),
                "precio_mediana": _decimal(item.get("precio_mediana")),
                "unidad": item.get("unidad") or "kg",
                "fuente": item.get("fuente", ""),
            })
        clave = respuesta.get("LastEvaluatedKey")
        if not clave:
            break
        consulta["ExclusiveStartKey"] = clave
    puntos.sort(key=lambda p: p["fecha"])
    return {"alimento": alimento, "dias": dias, "puntos": puntos}


NUTRIENTES_REQUERIDOS = (
    "kcal", "proteina", "grasa", "carbohidrato", "hierro", "calcio",
    "vitamina_a", "vitamina_c",
)


def _leer_nutri_lote(tabla, alimentos: list) -> dict:
    claves = [
        {"pk": f"NUTRI#{entrada['nombre']}", "fecha": "actual"}
        for entrada in alimentos
    ]
    try:
        salida = _batch_get_items(tabla, claves)
        return salida if salida is not None else {}
    except Exception:
        print(json.dumps({"evento": "nutri_lote_incompleto",
                          "claves": len(claves)}))
        return {}


def cargar_catalogo_alimentos(tabla=None) -> list:
    catalogo = json.loads(
        resolver_ruta_datos("catalogo_nutricional.json").read_text(
            encoding="utf-8"))
    alimentos = catalogo["alimentos"]
    if tabla is None:
        return alimentos
    nutri = _leer_nutri_lote(tabla, alimentos)
    salida = []
    for entrada in alimentos:
        combinado = dict(entrada)
        item = nutri.get(f"NUTRI#{entrada['nombre']}")
        if isinstance(item, dict):
            composicion = item.get("composicion")
            if (isinstance(composicion, dict)
                    and all(n in composicion and composicion[n] is not None
                            for n in NUTRIENTES_REQUERIDOS)):
                combinado["nutrientes"] = composicion
            for campo in ("grupo", "desperdicio", "rendimiento_coccion",
                          "porcion_minima_g", "porcion_maxima_g",
                          "estado_limites"):
                if campo in item:
                    combinado[campo] = item[campo]
        salida.append(combinado)
    return salida


def _ultimo_item(tabla, pk: str) -> dict | None:
    respuesta = tabla.query(
        KeyConditionExpression="pk = :pk",
        ExpressionAttributeValues={":pk": pk},
        ScanIndexForward=False,
        Limit=1,
    )
    items = respuesta.get("Items", [])
    return items[0] if items else None


def listar_precios(dynamodb, tabla_nombre: str) -> dict:
    tabla = dynamodb.Table(tabla_nombre)
    catalogo = cargar_catalogo_alimentos(tabla)
    config = cargar_configuracion()
    umbral_salto = float(config.get("UMBRAL_ALERTA_SALTO", 0.30))
    precios = []
    claves_precio = [f"PRICE#{e['nombre']}" for e in catalogo]
    items_precio = _leer_precios_lote(tabla, claves_precio)
    for entrada, item in zip(catalogo, items_precio):
        alimento = entrada["nombre"]
        if not item:
            continue
        fecha_cruda = _fecha_precio_item(item)
        fecha = fecha_cruda if _fecha_valida(fecha_cruda) else ""
        cambio_7d = _decimal(item.get("cambio_7d"))
        precios.append({
            "alimento": alimento,
            "grupo": entrada.get("grupo"),
            "precio_min": _decimal(item.get("precio_min")),
            "precio_max": _decimal(item.get("precio_max")),
            "precio_mediana": _decimal(item.get("precio_mediana")),
            "unidad": item.get("unidad") or "kg",
            "cambio_7d": cambio_7d,
            "alerta_salto": (
                cambio_7d is not None and abs(cambio_7d) >= umbral_salto),
            "fecha": fecha,
            "fuente": item.get("fuente", ""),
        })
    fechas = [p["fecha"] for p in precios if p["fecha"]]
    version_datos = max(fechas) if fechas else None
    edad = None
    if version_datos:
        edad = (hoy_utc() - date.fromisoformat(version_datos)).days
    por_fuente = {}
    tiendas = [t.strip() for t in config.get("INGESTA_TIENDAS", "").split(",")
               if t.strip()]
    fuentes = [f"vtex-{t}" for t in tiendas]
    claves_frescura = [f"META#freshness#{fuente}" for fuente in fuentes]
    items_frescura = _ultimos_items(tabla, claves_frescura)
    for fuente, item in zip(fuentes, items_frescura):
        fecha_cruda = str((item or {}).get("fecha") or "")[:10]
        fecha_dato = _fecha_valida(fecha_cruda)
        if fecha_dato:
            por_fuente[fuente] = {
                "fecha": fecha_cruda,
                "edad_dias": (hoy_utc() - fecha_dato).days,
            }
    return {
        "version_datos": version_datos,
        "edad_datos_dias": edad,
        "frescura_por_fuente": por_fuente,
        "precios": sorted(precios, key=lambda p: p["alimento"]),
    }


def _fecha_valida(valor) -> date | None:
    try:
        return date.fromisoformat(str(valor)[:10])
    except (TypeError, ValueError):
        return None


def _decimal(valor) -> float | None:
    if valor in (None, "") or isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


def canasta_sin_ranuras(sin_candidatos: list, revision: dict,
                        margen_abarrote: float, edad_datos) -> dict:
    return {
        "estado": "infactible",
        "objetivo": revision["objetivo"],
        "base_peso": "crudo",
        "costo_alimentos": None,
        "alimentos": [],
        "nutrientes": {},
        "margen_abarrote": round(margen_abarrote, 2),
        "costo_total": None,
        "perfil": "balanceado",
        "ranuras_sin_candidatos": sin_candidatos,
        "edad_datos": edad_datos,
        "mensaje": ("Sin candidatos disponibles para las ranuras: "
                    + ", ".join(sin_candidatos)),
        "conflicto": {"metas": revision["metas"],
                      "objetivo": revision["objetivo"],
                      "ranuras": sin_candidatos},
    }


def leer_cuerpo(evento) -> dict | None:
    texto = evento.get("body")
    if not isinstance(texto, str) or not texto.strip():
        return None
    try:
        cuerpo = json.loads(texto)
    except (TypeError, ValueError):
        return None
    return cuerpo if isinstance(cuerpo, dict) else None


def respuesta_invalida(motivo: str) -> dict:
    return {"statusCode": 400, "body": json.dumps(
        {"estado": "invalido", "motivo": motivo})}


def _revertir_cuota_plan(dynamodb, config: dict, fecha: str,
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


def plan(evento, contexto) -> dict:
    respuesta = _plan(evento, contexto)
    ruta = ruta_de_evento(evento)
    sub = sub_de_evento(evento) if ruta == "POST /cuenta/planes" else None
    if sub and respuesta.get("statusCode") == 200:
        try:
            datos = json.loads(respuesta.get("body") or "{}")
        except (TypeError, ValueError):
            datos = None
        if isinstance(datos, dict) and str(datos.get("estado", "")).startswith(
                ("optimo", "alternativa_")):
            try:
                config = cargar_configuracion()
                dynamodb = boto3.resource("dynamodb")
                cuerpo_peticion = leer_cuerpo(evento) or {}
                trigger = {
                    campo: cuerpo_peticion[campo]
                    for campo in ("persona", "objetivo", "metas",
                                  "alergias", "exclusiones", "dias")
                    if campo in cuerpo_peticion
                }
                nota = validar_nota_redaccion(
                    str(cuerpo_peticion.get("nota_redaccion") or ""))
                guardar_plan(
                    dynamodb.Table(config["DYNAMODB_TABLE"]), sub, datos,
                    nota_redaccion=nota, trigger=trigger)
            except Exception:
                print(json.dumps({"evento": "historial_no_guardado"}))
    return respuesta


def _plan(evento, contexto) -> dict:
    ruta = ruta_de_evento(evento)
    es_cuenta = ruta == "POST /cuenta/planes"
    sub = sub_de_evento(evento) if es_cuenta else None
    if es_cuenta and not sub:
        return {"statusCode": 401, "body": json.dumps(
            {"error": "autenticacion requerida"})}
    cuerpo = leer_cuerpo(evento)
    if cuerpo is None:
        return respuesta_invalida("cuerpo invalido")
    config = {**cargar_configuracion_nutricional(),
              **cargar_configuracion()}
    revision = validar(cuerpo)
    if revision["estado"] != "valido":
        return {"statusCode": 400, "body": json.dumps(revision)}
    if es_cuenta:
        huella_alpha = None
    else:
        revision_alpha = verificar_codigo_alpha(
            config, cuerpo.get("alpha_code"))
        if not revision_alpha["ok"]:
            return {"statusCode": 403, "body": json.dumps(
                {"error": revision_alpha["motivo"]})}
        huella_alpha = revision_alpha["hash"]
    dynamodb = boto3.resource("dynamodb")
    fecha_hoy = hoy_utc().isoformat()
    tabla = dynamodb.Table(config["DYNAMODB_TABLE"])
    if cuerpo.get("solo_revision") is True:
        return {"statusCode": 200, "body": json.dumps(revision)}
    if not tokens_globales_disponibles(
            dynamodb, config["DYNAMODB_TABLE"], fecha_hoy, config):
        return {"statusCode": 429, "body": json.dumps(
            {"error": "cupo diario de tokens agotado"})}
    if (not es_cuenta and huella_alpha
            and not tokens_alpha_disponibles(
                dynamodb, config["DYNAMODB_TABLE"], huella_alpha, config)):
        return {"statusCode": 429, "body": json.dumps(
            {"error": ALPHA_LIMITE_MENSAJE})}
    if (not es_cuenta and huella_alpha
            and not mensajes_alpha_disponibles(
                dynamodb, config["DYNAMODB_TABLE"], huella_alpha, config)):
        return {"statusCode": 429, "body": json.dumps(
            {"error": ALPHA_LIMITE_MENSAJE})}

    dias = revision["dias"]
    requerimientos = requerimientos_semanales(revision["requerimientos"], dias)
    metas = metas_semanales(revision["metas"], dias)
    objetivos = list(revision.get("objetivos", [revision["objetivo"]]))
    try:
        narrar_alternativa = max(
            0, int(cuerpo.get("narrar_alternativa", 0) or 0))
    except (TypeError, ValueError):
        narrar_alternativa = 0
    reintentar_narrativa = bool(cuerpo.get("reintentar_narrativa", False))
    nota_redaccion = validar_nota_redaccion(
        str(cuerpo.get("nota_redaccion") or ""))

    def revertir(reserva: int = 0) -> None:
        _revertir_cuota_plan(dynamodb, config, fecha_hoy,
                             huella_alpha, reserva)
    requerimientos_dia_bucket = {}
    pasos_bucket = {}
    requerimientos_bucket = {}
    for n, v in requerimientos.items():
        diario = v / dias
        paso = paso_requerimiento(diario)
        requerimientos_dia_bucket[n] = bucket_requerimiento(diario)
        pasos_bucket[n] = paso * dias
        requerimientos_bucket[n] = round(
            requerimientos_dia_bucket[n] * dias, 2)
    bandas_seguras = {
        n: banda_segura(requerimientos_bucket[n], FACTOR_BUCKET,
                        pasos_bucket[n])
        for n in requerimientos_bucket
    }
    holgura_proteina = pasos_bucket.get("proteina", 0.0) / (2.0 * dias)
    pisos, techos = derivar_pisos_y_techos(
        requerimientos_dia_bucket, config, dias,
        holgura_proteina_g_dia=holgura_proteina)
    for nutriente in MICRONUTRIENTES:
        techo = techos.get(nutriente)
        if techo is not None and nutriente in bandas_seguras:
            bandas_seguras[nutriente] = (
                bandas_seguras[nutriente][0], techo)
    metas_bucket = {
        n: bucket_meta_segura(n, m, requerimientos_bucket, pisos, techos)
        for n, m in metas.items()
    }
    ranuras_catalogo = cargar_ranuras(
        resolver_ruta_datos("grupos_intercambio.json"))
    margen_abarrote = (float(config.get("MARGEN_ABARROTE", 0))
                       * escala_temporal(dias))
    version_ingesta = tabla.get_item(
        Key={"pk": "META#version", "fecha": "actual"}).get("Item", {})
    version_ingesta = (version_ingesta.get("version") or "")
    version_precios = (version_ingesta[:10] if version_ingesta
                       else "sin_ingesta")
    clave = clave_plan(
        requerimientos, "+".join(objetivos), metas_bucket,
        tuple(revision["alergias"]), version_precios, dias,
        ranuras=ranuras_catalogo, margen_abarrote=margen_abarrote,
        perfil="balanceado", pisos_minimos=pisos, techos=techos,
        version_ingesta=version_ingesta,
        exclusiones=tuple(revision["exclusiones"]),
        bandas=bandas_seguras)
    cacheada = tabla.get_item(Key={"pk": f"CACHE#{clave}",
                                   "fecha": "actual"}).get("Item")
    ahora = int(time.time())
    nota_hash = hashlib.sha256(
        nota_redaccion.strip().lower().encode()).hexdigest()[:12]
    cacheada_vigente = None
    if cacheada and cacheada.get("expires_at", 0) > ahora:
        plan_cacheado = json.loads(cacheada["canasta"])
        todas = plan_cacheado.get("todas", [])
        datos_completos = (
            bool(todas)
            and plan_cacheado.get("version_plan") == VERSION_PLAN
            and all(
                "fuente" in alimento and "precio_kg" in alimento
                for alternativa in todas
                for alimento in alternativa.get("alimentos", []))
        )
        if datos_completos:
            cacheada_vigente = cacheada
    if cacheada_vigente is not None:
        narrada_previa = plan_cacheado.get("narrada", 0)
        misma_nota = plan_cacheado.get("nota_hash") == nota_hash
        misma_version_narrativa = (
            plan_cacheado.get("version_narrativa") == PROMPTS_VERSION)
        sin_cambio = (narrar_alternativa == narrada_previa and misma_nota
                      and misma_version_narrativa)
        if (sin_cambio and not reintentar_narrativa
                or narrar_alternativa >= len(todas)
                or not config.get("BEDROCK_MODEL_ID")):
            return {"statusCode": 200, "body": cacheada_vigente["canasta"]}
        if not contador_quota(dynamodb, config["DYNAMODB_TABLE"],
                              fecha_hoy,
                              int(config.get("QUOTA_DIARIA", 200))):
            return {"statusCode": 429, "body": json.dumps(
                {"error": "cupo diario agotado"})}
        if (not es_cuenta and huella_alpha
                and not consumir_mensaje_alpha(
                    dynamodb, config["DYNAMODB_TABLE"], huella_alpha, config)):
            revertir()
            return {"statusCode": 429, "body": json.dumps(
                {"error": ALPHA_LIMITE_MENSAJE})}
        try:
            respuesta = renarrar_alternativa(
                config, tabla, clave, cacheada_vigente, plan_cacheado,
                narrar_alternativa, nota_redaccion, nota_hash,
                dynamodb=dynamodb,
                fecha=fecha_hoy, alpha_hash=huella_alpha)
        except Exception:
            revertir()
            raise
        if respuesta.get("statusCode") == 429:
            revertir()
        return respuesta
    if not contador_quota(dynamodb, config["DYNAMODB_TABLE"], fecha_hoy,
                          int(config.get("QUOTA_DIARIA", 200))):
        return {"statusCode": 429, "body": json.dumps(
            {"error": "cupo diario agotado"})}
    if (not es_cuenta and huella_alpha
            and not consumir_mensaje_alpha(
                dynamodb, config["DYNAMODB_TABLE"], huella_alpha, config)):
        revertir()
        return {"statusCode": 429, "body": json.dumps(
            {"error": ALPHA_LIMITE_MENSAJE})}

    try:
        alimentos, excluidos, edad_datos = construir_alimentos(
            dynamodb, config["DYNAMODB_TABLE"],
            cargar_catalogo_alimentos(tabla), tabla=tabla)
    except Exception:
        revertir()
        raise
    if "max_proteina" in objetivos:
        alimentos, ranuras_catalogo = filtrar_para_max_proteina(
            alimentos, ranuras_catalogo)
    excluidos_por_usuario = ids_excluidos(
        alimentos, revision["alergias"], revision["exclusiones"])
    ranuras, sin_candidatos = ranuras_del_catalogo(
        ranuras_catalogo, alimentos)
    if sin_candidatos:
        revertir()
        canasta = canasta_sin_ranuras(
            sin_candidatos, revision, margen_abarrote, edad_datos)
        return {"statusCode": 200, "body": json.dumps(canasta)}
    try:
        alternativas = resolver_alternativas(
            alimentos, requerimientos_bucket, "balanceado",
            presupuesto=None,
            alergias=excluidos_por_usuario,
            margen_abarrote=margen_abarrote,
            objetivo=revision.get("objetivo_solver", "min_costo"),
            metas=metas_bucket,
            pisos_minimos=pisos,
            techos=techos,
            escala_hogar=escala_temporal(dias),
            ranuras=ranuras,
            K=int(config.get("MGA_K", MGA_K_DEFAULT)),
            delta=float(config.get("MGA_DELTA", MGA_DELTA_DEFAULT)),
            bandas_seguras=bandas_seguras,
        )
    except Exception:
        revertir()
        raise
    for alternativa in alternativas:
        alternativa["objetivo"] = revision["objetivo"]
        alternativa["objetivos"] = objetivos
        alternativa["base_peso"] = "crudo"
    narrada = min(narrar_alternativa, len(alternativas) - 1)
    canasta = dict(alternativas[narrada])
    canasta["todas"] = alternativas
    canasta["objetivos"] = objetivos
    canasta["dias"] = dias
    canasta["alternativas"] = [
        a for i, a in enumerate(alternativas) if i != narrada
    ]
    canasta["narrada"] = narrada
    canasta["nota_hash"] = nota_hash
    canasta["version_narrativa"] = PROMPTS_VERSION
    canasta["version_plan"] = VERSION_PLAN
    canasta["excluidos"] = [e[0] for e in excluidos]
    canasta["clamps"] = revision["clamps"]
    canasta["edad_datos"] = edad_datos
    canasta["ranuras_sin_candidatos"] = sin_candidatos
    canasta["aviso_datos"] = (f"precios de hace {edad_datos} dias"
                              if edad_datos is not None and edad_datos > 1
                              else None)
    print(json.dumps({"evento": "alimentos_excluidos",
                      "alimentos": canasta["excluidos"]}))
    if any(str(a.get("estado", "")).startswith(("optimo", "alternativa_"))
           for a in alternativas):
        costos = [a["costo_total"] for a in alternativas
                  if a.get("costo_total") is not None]
        if costos:
            canasta["rango_costo"] = {"min": min(costos), "max": max(costos)}
    if canasta["estado"] == "infactible":
        canasta["mensaje"] = (
            "La canasta no alcanza con las metas declaradas; ajusta el "
            "objetivo en la conversacion.")
        canasta["conflicto"] = {"metas": revision["metas"],
                                "objetivo": revision["objetivo"],
                                "objetivos": objetivos}
        revertir()
        return {"statusCode": 200, "body": json.dumps(canasta)}
    estado_canasta = str(canasta["estado"])
    if not (estado_canasta.startswith("optimo")
            or estado_canasta.startswith("alternativa_")):
        revertir()
        return {"statusCode": 200, "body": json.dumps(canasta)}

    try:
        recetas = filtrar_por_ingredientes(
            recetario_ambiente(config), canasta["alimentos"])
    except Exception:
        revertir()
        raise
    try:
        reserva_menu = reservar_tokens(
            dynamodb, config["DYNAMODB_TABLE"], fecha_hoy, config,
            huella_alpha,
            estimar_tokens(
                _mensajes_menu(canasta, recetas, nota_redaccion),
                MAX_TOKENS_MENU)
            * INTENTOS_BEDROCK)
    except Exception:
        revertir()
        raise
    if reserva_menu is None:
        revertir()
        return {"statusCode": 429, "body": json.dumps(
            {"error": "cupo diario de tokens agotado"})}
    uso_total = {"input_tokens": 0, "output_tokens": 0}

    def acumular_uso(uso):
        if isinstance(uso, dict):
            uso_total["input_tokens"] += int(
                uso.get("input_tokens", 0) or 0)
            uso_total["output_tokens"] += int(
                uso.get("output_tokens", 0) or 0)

    try:
        menu = redactar_menu(
            config, canasta, recetas, nota_redaccion, on_uso=acumular_uso)
    except Exception as error:
        print(json.dumps({"evento": "bedrock_error",
                          "rol": "narrativa",
                          "tipo": type(error).__name__}))
        menu = None
    try:
        liquidar_tokens(
            dynamodb, config["DYNAMODB_TABLE"], fecha_hoy, config,
            uso_total, huella_alpha, reserva_menu)
    except Exception:
        revertir(reserva_menu)
        raise
    if menu is None:
        canasta["menu"] = menu_determinista(
            canasta, nota_redaccion=nota_redaccion)
    else:
        canasta["menu"] = menu

    tabla.put_item(Item=item_cache(clave, canasta))
    return {"statusCode": 200, "body": json.dumps(canasta)}


def renarrar_alternativa(config: dict, tabla, clave: str, cacheada: dict,
                         plan_cacheado: dict, narrar_alternativa: int,
                         nota_redaccion: str, nota_hash: str,
                         dynamodb=None, fecha: str | None = None,
                         alpha_hash: str | None = None) -> dict:
    todas = plan_cacheado.get("todas", [])
    if narrar_alternativa >= len(todas):
        return {"statusCode": 200, "body": cacheada["canasta"]}
    elegida = dict(todas[narrar_alternativa])
    elegida["base_peso"] = "crudo"
    elegida["dias"] = plan_cacheado.get("dias", 7)
    elegida["objetivos"] = plan_cacheado.get("objetivos", [])
    recetas = filtrar_por_ingredientes(
        recetario_ambiente(config),
        elegida["alimentos"],
    )
    reserva_menu = 0
    uso_total = {"input_tokens": 0, "output_tokens": 0}
    if dynamodb is not None and fecha:
        try:
            reserva_menu = reservar_tokens(
                dynamodb, config["DYNAMODB_TABLE"], fecha, config,
                alpha_hash,
                estimar_tokens(
                    _mensajes_menu(elegida, recetas, nota_redaccion),
                    MAX_TOKENS_MENU)
                * INTENTOS_BEDROCK)
        except Exception:
            liberar_reserva_tokens(
                dynamodb, config["DYNAMODB_TABLE"], fecha, alpha_hash,
                reserva_menu)
            return {"statusCode": 429, "body": json.dumps(
                {"error": "cupo diario de tokens agotado"})}
        if reserva_menu is None:
            return {"statusCode": 429, "body": json.dumps(
                {"error": "cupo diario de tokens agotado"})}

    def acumular_uso(uso):
        if dynamodb is not None and fecha and isinstance(uso, dict):
            uso_total["input_tokens"] += int(
                uso.get("input_tokens", 0) or 0)
            uso_total["output_tokens"] += int(
                uso.get("output_tokens", 0) or 0)

    try:
        menu = redactar_menu(
            config, elegida, recetas, nota_redaccion,
            on_uso=acumular_uso if dynamodb is not None else None)
    except Exception as error:
        print(json.dumps({"evento": "bedrock_error",
                          "rol": "narrativa",
                          "tipo": type(error).__name__}))
        menu = None
    if dynamodb is not None and fecha:
        try:
            liquidar_tokens(
                dynamodb, config["DYNAMODB_TABLE"], fecha, config,
                uso_total, alpha_hash, reserva_menu)
        except Exception:
            liberar_reserva_tokens(
                dynamodb, config["DYNAMODB_TABLE"], fecha, alpha_hash,
                reserva_menu)
            raise
    elegida["menu"] = menu or menu_determinista(
        elegida, nota_redaccion=nota_redaccion)
    todas[narrar_alternativa] = elegida
    plan_cacheado["todas"] = todas
    plan_cacheado["base_peso"] = "crudo"
    plan_cacheado["narrada"] = narrar_alternativa
    plan_cacheado["nota_hash"] = nota_hash
    plan_cacheado["version_narrativa"] = PROMPTS_VERSION
    plan_cacheado["version_plan"] = VERSION_PLAN
    plan_cacheado["alternativas"] = [
        a for i, a in enumerate(todas) if i != narrar_alternativa
    ]
    plan_cacheado.update({
        "estado": elegida["estado"],
        "objetivo": elegida.get("objetivo"),
        "base_peso": "crudo",
        "dias": elegida.get("dias", plan_cacheado.get("dias", 7)),
        "costo_alimentos": elegida.get("costo_alimentos"),
        "costo_total": elegida.get("costo_total"),
        "alimentos": elegida["alimentos"],
        "nutrientes": elegida.get("nutrientes", {}),
        "margen_abarrote": elegida.get("margen_abarrote"),
        "menu": elegida["menu"],
    })
    for campo in ("cobertura_micronutrientes", "nutrientes_relajados"):
        if campo in elegida:
            plan_cacheado[campo] = elegida[campo]
        else:
            plan_cacheado.pop(campo, None)
    tabla.put_item(Item=item_cache(clave, plan_cacheado))
    return {"statusCode": 200, "body": json.dumps(plan_cacheado)}
