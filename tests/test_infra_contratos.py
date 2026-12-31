import json
import unittest
from pathlib import Path

from src.catalogo import TERMINOS
from src.requerimientos import GRUPOS_MICRONUTRIENTES
from scripts.build_zips import MODULOS

RAIZ = Path(__file__).resolve().parents[1]


def leer(ruta: str) -> str:
    return (RAIZ / ruta).read_text(encoding="utf-8")


class PruebasContratosInfra(unittest.TestCase):
    def test_guardrail_deniega_temas_y_iam_puede_aplicarlo(self):
        guardrail = leer("infra/guardrail.tf")
        self.assertIn("topic_policy_config", guardrail)
        self.assertIn("topics_config", guardrail)
        self.assertIn("DENY", guardrail)
        producto = leer("infra/producto.tf")
        self.assertIn("bedrock:ApplyGuardrail", producto)
        self.assertIn("bedrock:GetGuardrail", producto)

    def test_recetario_se_sube_con_terraform(self):
        self.assertIn('resource "aws_s3_object" "recetario"',
                      leer("infra/recetario.tf"))

    def test_pipeline_repara_particiones_de_staging(self):
        asl = leer("infra/stepfunctions.asl.json")
        self.assertIn("MSCK REPAIR TABLE staging_precios", asl)
        self.assertIn("MSCK REPAIR TABLE staging_mayorista", asl)

    def test_pipeline_falla_la_ejecucion_ante_error(self):
        asl = leer("infra/stepfunctions.asl.json")
        bloque = asl.split('"FalloPipeline": {')[1]
        self.assertIn('"Type": "Fail"', bloque)
        self.assertNotIn("sns:publish", bloque)

    def test_sisap_esta_fuera_del_pipeline_activo(self):
        self.assertFalse((RAIZ / ".github/workflows/ingesta-sisap.yml").exists())
        lakehouse = leer("infra/lakehouse.tf")
        self.assertNotIn('fuente  = "sisap"', lakehouse)
        self.assertNotIn("sisap_github", leer("infra/iam.tf"))

    def test_staging_escrito_por_silver_es_hive_bajo_staging(self):
        silver = leer("src/silver_lambda.py")
        self.assertIn('f"{carpeta}/{particion}/{fuente}-"', silver)
        staging_ddl = leer("sql/staging_precios_ddl.sql")
        self.assertIn("LOCATION 's3://${staging_bucket}/staging/'",
                      staging_ddl)

    def test_amplify_no_usa_monorepo_y_apunta_a_frontend_out(self):
        amplify = leer("infra/amplify.tf")
        self.assertNotIn("AMPLIFY_MONOREPO_APP_ROOT", amplify)
        self.assertIn('baseDirectory = "frontend/out"', amplify)
        self.assertIn('"(cd frontend && npm ci && npm run build)"', amplify)

    def test_ci_y_cd_cubren_validate_frontend_y_despliegue(self):
        ci = leer(".github/workflows/ci.yml")
        self.assertIn("terraform -chdir=infra validate", ci)
        self.assertIn("npm run build", ci)
        deploy = leer(".github/workflows/deploy.yml")
        self.assertIn("terraform plan", deploy)
        self.assertIn("terraform apply", deploy)
        self.assertIn("TF_STATE_BUCKET", deploy)
        self.assertIn("-backend-config", deploy)
        self.assertIn("pipeline_state_machine_arn", deploy)
        self.assertIn("start-execution", deploy)
        self.assertIn('backend "s3"', leer("infra/providers.tf"))
        self.assertTrue((RAIZ / "infra" / "terraform.dev.tfvars").is_file())
        self.assertTrue((RAIZ / "infra" / "terraform.prod.tfvars").is_file())

    def test_tfvars_tienen_claves_de_configuracion_de_planes(self):
        for archivo in ("infra/terraform.dev.tfvars",
                        "infra/terraform.prod.tfvars",
                        "infra/terraform.tfvars.example"):
            contenido = leer(archivo)
            for clave in ("MARGEN_ABARROTE", "QUOTA_DIARIA", "MGA_K",
                          "MGA_DELTA", "BRECHA_FACTOR_PRESENTACION",
                          "BRECHA_FACTOR_MARGEN", "UMBRAL_ALERTA_SALTO",
                          "ALPHA_MAX_MENSAJES", "ALPHA_MAX_TOKENS",
                          "QUOTA_TOKENS_DIARIA", "ALPHA_CODIGOS_HASH"):
                self.assertIn(clave, contenido, f"{archivo}: {clave}")
        for archivo in ("infra/terraform.dev.tfvars",
                        "infra/terraform.prod.tfvars"):
            contenido = leer(archivo)
            self.assertIn("ALPHA_AUTO", contenido, archivo)
            self.assertNotIn("NOMBRES_OBLIGATORIOS", contenido, archivo)

    def test_cognito_y_rutas_de_cuenta(self):
        cognito = leer("infra/cognito.tf")
        self.assertIn("allow_admin_create_user_only = true", cognito)
        self.assertIn("ALLOW_USER_PASSWORD_AUTH", cognito)
        self.assertIn("ALLOW_REFRESH_TOKEN_AUTH", cognito)
        producto = leer("infra/producto.tf")
        for ruta in ("POST /cuenta/planes", "POST /cuenta/conversacion",
                     "GET /cuenta/perfil", "PUT /cuenta/perfil",
                     "GET /cuenta/planes"):
            self.assertIn(ruta, producto)
        self.assertIn('resource "aws_apigatewayv2_authorizer" "cognito"',
                      producto)
        self.assertIn("allow_headers = [\"content-type\", \"authorization\"]",
                      producto)
        amplify = leer("infra/amplify.tf")
        self.assertIn("NEXT_PUBLIC_COGNITO_CLIENT_ID", amplify)
        frontend = leer("frontend/app/planificador/page.tsx")
        self.assertIn("CuentaBarra", frontend)
        self.assertIn("/cuenta/conversacion", frontend)
        self.assertIn("/cuenta/planes", frontend)
        self.assertIn("/cuenta/perfil", frontend)
        self.assertNotIn("esTitular", frontend)
        self.assertNotIn("accesoConfirmado", frontend)
        self.assertNotIn("nombre y apellido", frontend)
        self.assertIn("guardarPerfilCuenta", frontend)
        self.assertIn("perfilInicial", frontend)
        self.assertIn("borradorFormulario", frontend)
        bloque_chat = frontend.split("const enviarMensaje")[1].split(
            "const optimizar")[0]
        self.assertIn("perfilInicial", bloque_chat)
        self.assertIn("borradorFormulario", bloque_chat)
        self.assertIn("notaBasePlan", bloque_chat)
        self.assertIn("Actualizando tu menu con tu preferencia",
                      bloque_chat)
        self.assertIn("reintentar_narrativa: true", bloque_chat)
        self.assertIn("Actualizando tu plan con el cambio solicitado",
                      bloque_chat)
        confirmacion = leer("frontend/components/Confirmacion.tsx")
        self.assertIn("Metas del objetivo", confirmacion)
        self.assertIn("Requerimientos diarios de referencia", confirmacion)
        self.assertIn("tieneMeta", confirmacion)
        self.assertNotIn("(base)", confirmacion)
        self.assertIn("prioridad alta", confirmacion)
        mosaico = leer("frontend/components/MosaicoObjetivos.tsx")
        self.assertIn("onCambio", mosaico)
        chat = leer("frontend/components/Chat.tsx")
        self.assertIn("<textarea", chat)
        self.assertIn("entradaRef", chat)
        self.assertIn("El asistente ya recibe los datos del formulario",
                      chat)
        menu = leer("frontend/components/MenuSemanal.tsx")
        self.assertIn("detalleIngrediente", menu)
        self.assertIn("etiquetaTienda", menu)
        self.assertIn("Indicacion aplicada al menu", menu)
        canasta = leer("frontend/components/CanastaVista.tsx")
        self.assertIn("Tienda", canasta)
        self.assertIn("Precio/kg", canasta)
        cognito_ts = leer("frontend/lib/cognito.ts")
        self.assertIn("USER_PASSWORD_AUTH", cognito_ts)
        self.assertIn("REFRESH_TOKEN_AUTH", cognito_ts)
        self.assertIn("sessionStorage", cognito_ts)

    def test_pipeline_automatiza_lakehouse_y_catalogo(self):
        asl = leer("infra/stepfunctions.asl.json")
        for estado in ("CrearSilverPreciosDDL", "CrearGoldDDL",
                       "CargarCatalogo", "CargarMapeoMayorista",
                       "ConstruirGold"):
            self.assertIn(estado, asl)
        self.assertNotIn("LimpiarGold", asl)
        self.assertNotIn("gold_limpieza_sql", leer("infra/lakehouse.tf"))
        lakehouse = leer("infra/lakehouse.tf")
        self.assertIn("jsonencode(templatefile", lakehouse)
        self.assertIn("BRECHA_FACTOR_PRESENTACION", lakehouse)
        self.assertIn("catalogo_loader.function_name", lakehouse)

    def test_observabilidad_cubre_chat_y_narrativa(self):
        observabilidad = leer("infra/observability.tf")
        self.assertIn("rechazos_guardrail_narrativa", observabilidad)
        self.assertIn("aws_cloudwatch_log_group.planes.name", observabilidad)

    def test_iam_separa_roles_y_acota_recurso_bedrock(self):
        iam = leer("infra/iam.tf")
        for rol in ('resource "aws_iam_role" "scrapers"',
                    'resource "aws_iam_role" "silver"',
                    'resource "aws_iam_role" "dataloader"',
                    'resource "aws_iam_role" "catalogo_loader"'):
            self.assertIn(rol, iam)
        politica_silver = iam.split('data "aws_iam_policy_document" "silver"')[1]
        politica_silver = politica_silver.split(
            'resource "aws_iam_role_policy" "silver"')[0]
        self.assertIn("dynamodb:Query", politica_silver)
        producto = leer("infra/producto.tf")
        self.assertNotIn('Resource = ["*"]', producto)
        self.assertIn("foundation-model/openai.gpt-oss-120b-1:0", producto)
        self.assertIn("dynamodb:BatchGetItem", producto)
        self.assertNotIn('"dynamodb:Scan"', producto)
        politica_chat = producto.split('resource "aws_iam_role_policy" "chat"')[1]
        politica_chat = politica_chat.split('resource "aws_iam_role" "planes"')[0]
        self.assertIn("dynamodb:GetItem", politica_chat)
        self.assertIn("dynamodb:UpdateItem", politica_chat)
        runbook = leer("docs/despliegue_f0.md")
        self.assertIn("ALPHA_CODIGOS_HASH", runbook)
        self.assertIn("sha256", runbook)
        pagina = leer("frontend/app/planificador/page.tsx")
        bloque_revision = pagina.split("const revisarTrigger")[1].split(
            "const solicitarPlan")[0]
        self.assertIn("respuesta.status === 403", bloque_revision)
        self.assertIn("detalle?.error", bloque_revision)
        self.assertIn("datos.rechazado", pagina)
        self.assertIn("mensajesLocales", pagina)
        aviso = leer("frontend/components/AvisoDatos.tsx")
        self.assertIn("if (edad <= 0)", aviso)
        self.assertIn("Precios de ayer", aviso)
        lakehouse = leer("infra/lakehouse.tf")
        self.assertNotIn('Resource = ["*"]', lakehouse)
        self.assertIn("Resource = [aws_athena_workgroup.principal.arn]",
                      lakehouse)
        self.assertNotIn("log-group:/aws/lambda/${var.project}-${var.environment}-*",
                         iam)

    def test_lambdas_tienen_hash_condicional_para_validate_limpio(self):
        for ruta in ("infra/lambdas.tf", "infra/lakehouse.tf",
                     "infra/producto.tf", "infra/catalogo_loader.tf"):
            contenido = leer(ruta)
            self.assertIn("fileexists(", contenido, ruta)

    def test_pipeline_vtex_se_ejecuta_por_tienda(self):
        lakehouse = leer("infra/lakehouse.tf")
        self.assertIn("for tienda in split", lakehouse)
        self.assertIn("tienda  = tienda", lakehouse)
        asl = leer("infra/stepfunctions.asl.json")
        self.assertIn('"Payload.$": "$"', asl)

    def test_frontend_sin_presupuesto_ni_campos_medicos_y_con_objetivos_multiples(self):
        mosaico = leer("frontend/components/MosaicoObjetivos.tsx")
        for eliminado in ("embarazo", "lactancia", "condicionesMedicas",
                          "condiciones_medicas", "PRESUPUESTO_INICIAL",
                          "presupuesto_semanal"):
            self.assertNotIn(eliminado, mosaico)
        for esperado in ("tipos:", "min_calorias", "alternarObjetivo",
                         "aria-pressed={activo}", "Mis datos"):
            self.assertIn(esperado, mosaico)
        self.assertNotIn("OBJETIVOS_FORMULARIO", mosaico)
        confirmacion = leer("frontend/components/Confirmacion.tsx")
        self.assertNotIn("Presupuesto semanal", confirmacion)
        self.assertIn("objetivos", confirmacion)
        pagina = leer("frontend/app/planificador/page.tsx")
        self.assertIn("contexto_borrador", pagina)
        self.assertIn("sinLimiteTurnos={Boolean(sesion)}", pagina)
        chat = leer("frontend/components/Chat.tsx")
        self.assertNotIn("embarazo", chat)
        self.assertNotIn("condiciones_medicas", chat)
        self.assertNotIn("presupuesto_semanal", chat)
        self.assertNotIn("onNombre", chat)
        self.assertNotIn("chat-datos", chat)

    def test_frontend_historial_dos_columnas_chat_optimista_y_paginacion(self):
        pagina = leer("frontend/app/planificador/page.tsx")
        for esperado in (
            "planificador-columnas",
            "planificador-plan-columna",
            "abrirPlanHistorial",
            "actualizandoPlanChat",
            'setMensajesLocales([{ role: "user", content: texto }])',
        ):
            self.assertIn(esperado, pagina)
        chat = leer("frontend/components/Chat.tsx")
        for esperado in ("burbuja-pensando", "chat-compositor",
                         "chat-enviar", "actualizando"):
            self.assertIn(esperado, chat)
        cuenta = leer("frontend/components/CuentaBarra.tsx")
        self.assertIn("onAbrirPlan", cuenta)
        self.assertIn("Ver plan", cuenta)
        menu = leer("frontend/components/MenuSemanal.tsx")
        self.assertIn("menu-dias-mosaico", menu)
        self.assertIn("diaActivo", menu)
        tabla = leer("frontend/components/TablaPrecios.tsx")
        self.assertIn("PAGE_SIZE = 10", tabla)
        self.assertIn("paginacion", tabla)
        grafico = leer("frontend/components/GraficoEvolucion.tsx")
        self.assertIn("grafico-resumen", grafico)
        self.assertIn("positivo", grafico)
        self.assertIn("rango * 0.18", grafico)
        css = leer("frontend/app/css/global.css")
        self.assertIn(".planificador-columnas", css)
        self.assertIn("repeat(3, minmax(0, 1fr))", css)
        self.assertIn("@keyframes pulso-pensando", css)
        self.assertIn(".menu-dias-mosaico", css)

    def test_frontend_muestra_antiguedad_y_alerta_salto(self):
        canasta = leer("frontend/components/CanastaVista.tsx")
        self.assertIn("Antiguedad", canasta)
        self.assertIn("edad_precio", canasta)
        tabla = leer("frontend/components/TablaPrecios.tsx")
        self.assertIn("p.alerta_salto", tabla)
        self.assertIn("{p.fecha", tabla)
        self.assertIn("Unidad", tabla)
        self.assertIn('{p.unidad === "L" ? "L" : "kg"}', tabla)
        dashboard = leer("frontend/app/dashboard/page.tsx")
        self.assertIn("precio.unidad", dashboard)
        grafico = leer("frontend/components/GraficoEvolucion.tsx")
        self.assertIn("etiquetaUnidad", grafico)
        self.assertIn("p.unidad", grafico)

    def test_docs_filtros_de_rechazo_en_plural(self):
        for archivo in ("Architecture.md", "AGENTS.md"):
            self.assertNotIn("single rejection-rate log metric filter",
                             leer(archivo))
        self.assertIn("rejection-rate log metric filters",
                      leer("Architecture.md"))

    def test_gold_persiste_unidad_y_joins_por_unidad(self):
        ddl = leer("sql/gold_ddl.sql")
        self.assertIn("unidad string", ddl)
        sql = leer("sql/gold.sql")
        self.assertIn("g.unidad", sql)
        self.assertIn("AND p7.unidad = g.unidad", sql)
        self.assertIn("AND p30.unidad = g.unidad", sql)
        self.assertIn("AND v.unidad = g.unidad", sql)
        self.assertIn("unidad = s.unidad", sql)
        carga = leer("sql/carga_dynamodb.sql")
        self.assertIn("unidad", carga)

    def test_catalogo_completo_tiene_clase_de_categoria(self):
        from src.catalogo import PRODUCTO_CLASE
        catalogo = json.loads(leer("data/catalogo_nutricional.json"))
        for alimento in catalogo["alimentos"]:
            self.assertIn(alimento["nombre"], PRODUCTO_CLASE,
                          alimento["nombre"])
        self.assertEqual(len(catalogo["requerimientos"]), 88)

    def test_frontend_reconoce_alternativas_como_factibles(self):
        pagina = leer("frontend/app/planificador/page.tsx")
        self.assertIn('plan.estado.startsWith("alternativa_")', pagina)

    def test_alertas_rechazo_guardrail_llegan_a_sns(self):
        observabilidad = leer("infra/observability.tf")
        self.assertIn("aws_cloudwatch_log_metric_filter", observabilidad)
        self.assertIn("aws_cloudwatch_metric_alarm", observabilidad)

    def test_silver_empaqueta_factores_de_conversion(self):
        datos = MODULOS["silver"].get("datos", [])
        self.assertIn(("data/factores_conversion.json",
                       "data/factores_conversion.json"), datos)


class PruebasContratosDatos(unittest.TestCase):
    def test_catalogo_tiene_22_grupos_y_sin_etiquetas_huerfanas(self):
        catalogo = json.loads(leer("data/catalogo_nutricional.json"))
        esperados = {nombre for _, _, _, nombre in GRUPOS_MICRONUTRIENTES}
        presentes = {fila["grupo_etario"]
                     for fila in catalogo["requerimientos"]}
        self.assertEqual(presentes, esperados)

    def test_candidatos_de_ranuras_existen_y_tienen_termino(self):
        catalogo = json.loads(leer("data/catalogo_nutricional.json"))
        nombres = {alimento["nombre"] for alimento in catalogo["alimentos"]}
        ranuras = json.loads(leer("data/grupos_intercambio.json"))["ranuras"]
        for ranura in ranuras:
            for candidato in ranura["candidatos"]:
                self.assertIn(candidato, nombres, ranura["ranura"])
                self.assertIn(candidato, TERMINOS, ranura["ranura"])

    def test_catalogo_completo_tiene_termino_de_busqueda(self):
        catalogo = json.loads(leer("data/catalogo_nutricional.json"))
        for alimento in catalogo["alimentos"]:
            self.assertIn(alimento["nombre"], TERMINOS, alimento["nombre"])
