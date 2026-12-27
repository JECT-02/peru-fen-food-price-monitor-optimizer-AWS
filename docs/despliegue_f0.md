# Runbook de despliegue F0 (`dev`)

Comandos exactos en orden de ejecucion para las tareas de `tasks_fase2.md`. Cada paso que toca AWS requiere aprobacion previa del usuario. Estado actual: credenciales vacias en `.env`; pasos 2 en adelante bloqueados hasta llenarlas.

## Paso 0. Credenciales (solo usuario)

1. Consola AWS → IAM → usuario de Terraform → Security credentials → Create access key.
2. Llenar en `.env`: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` (y `AWS_SESSION_TOKEN` solo si son llaves temporales).
3. Verificacion: `. .\scripts\cargar_env.ps1` (debe decir "Credenciales de .env cargadas") y `aws sts get-caller-identity` (debe devolver el ARN del usuario).

## Paso 1. Plan (tarea 2)

```
. .\scripts\cargar_env.ps1
terraform -chdir=infra plan
```

Revision punto por punto del plan antes de aprobar: 4 buckets S3 (bronze, staging, athena-resultados, recetario) con bloqueo publico y cifrado, 1 objeto `recetario.json` en el bucket de recetario, roles y politicas IAM (scrapers, chat, planes, stepfunctions), 7 log groups (retencion 14), 1 topico SNS + 1 suscripcion email, 1 Budget (10 USD), 1 guardrail de Bedrock con su version, 7 Lambdas (arm64, python3.12: scraper-vtex, scraper-sisap, silver, dynamodb-loader, planes, chat, catalogo-loader), 2 schedules, 1 API Gateway HTTP, 1 workgroup Athena, 1 tabla DynamoDB y 12 parametros SSM. Cero recursos que se deban reemplazar o destruir.

## Paso 2. Apply (tarea 3, con visto bueno)

```
terraform -chdir=infra apply
```

Verificaciones posteriores: outputs (`bronze_bucket`, `sns_topic_arn`, `lambda_vtex`, `lambda_sisap`, `param_root`, `api_endpoint`, `frontend_domain`, `guardrail_id`, `guardrail_version`); confirmar el email de suscripcion SNS que llega a jhon.cruz.t@uni.pe (tarea 5); Budget visible en consola Billing (tarea 9); confirmar que `s3://fen-monitor-dev-recetario/recetario.json` existe.

## Paso 3. Lambdas (tareas 6-8)

```
python scripts\build_zips.py
terraform -chdir=infra apply
```

Verificaciones: `aws lambda get-function --function-name fen-monitor-dev-scraper-vtex` (architectures=RPM? arm64, timeout 900, runtime python3.12), igual para scraper-sisap; `aws ssm get-parameters-by-path --path /fen-monitor/dev` (12 llaves).

## Paso 3b. Lakehouse Athena (orden de ejecucion)

Ejecutar en la consola o CLI de Athena (`aws athena start-query-execution` con el workgroup `fen-monitor-dev`), reemplazando `REEMPLAZAR-BUCKET-STAGING` por `fen-monitor-dev-staging`. El `MSCK REPAIR TABLE` de staging lo ejecuta el pipeline en cada corrida antes de los `MERGE` (`RepararStagingPrecios` y `RepararStagingMayorista` en `infra/stepfunctions.asl.json`); solo hace falta el `ALTER TABLE ... ADD PARTITION` manual si el catalogo no detecta particiones en la primera carga:

1. `sql/silver_ddl.sql` (tablas Iceberg `silver_precios` y `silver_mayorista`)
2. `sql/gold_ddl.sql` (tabla Iceberg `gold_metricas_diarias`)
3. `sql/mapeo_mayorista_ddl.sql` y luego `sql/mapeo_mayorista.sql` (mapeo estatico, una sola vez)
4. `sql/staging_ddl.sql` (tablas externas `staging_precios` y `staging_mayorista`; corregir el LOCATION)

Los pasos `MERGE` (`sql/silver_merge.sql` y `sql/silver_merge_mayorista.sql`), `DELETE`/`INSERT` de Gold (`sql/gold_limpieza.sql`, `sql/gold.sql`) y la consulta de carga (`sql/carga_dynamodb.sql`) no se ejecutan manualmente: los dispara Step Functions en cada corrida (`infra/stepfunctions.asl.json` inyecta el SQL via `templatefile`).

Posterior a la primera corrida: invocar `fen-monitor-dev-catalogo-loader` con el evento `{"catalogo": <contenido de data/catalogo_nutricional.json>, "tabla": "fen-monitor-dev-precios"}`; solo carga `NUTRI#` (los requerimientos viven en configuracion versionada, no en DynamoDB). El recetario `data/recetario.json` lo sube Terraform al bucket `recetario`; no hay paso manual de S3.

## Paso 3c. Frontend en Amplify

El recurso `aws_amplify_app` (`infra/amplify.tf`) crea la app con el build spec de Next.js export estatico y conecta el repositorio cuando `github_access_token` tiene valor en `terraform.tfvars`; sin token la app queda creada y la conexion se hace luego. La rama `main` se publica en el output `frontend_domain` y el CORS de la API apunta al dominio de Amplify automaticamente. Pendientes manuales de la ventana: habilitar `deepseek.v3.2` en Bedrock Model access y confirmar la suscripcion SNS desde el correo de `alert_email`.

## Paso 4. Validacion manual (tareas 10-13)

```
aws lambda invoke --function-name fen-monitor-dev-scraper-vtex out_vtex.json
aws lambda invoke --function-name fen-monitor-dev-scraper-sisap out_sisap.json
```

Verificar en `out_*.json` el resumen (escritos vs fallos) y en Bronze: `aws s3 ls s3://fen-monitor-dev-bronze/bronze/ --recursive` (rutas `bronze/vtex-{tienda}/year=/...` y `bronze/sisap-{mercado}/...`). Revisar logs CloudWatch de cada funcion. Verificar consumo registrado en Billing.

## Paso 5. Corrida de 7 dias (tareas 15-18)

Los schedules quedan activos tras el apply. Registro diario en `docs/bitacora.md` con esta plantilla:

```
## Dia N (fecha). Corrida F0

- VTEX: ejecuciones 2 | objetos escritos | fallos | latencia media | bloqueos (codigos http)
- SISAP: ejecuciones 2 | objetos escritos | fallos | latencia media
- Costo acumulado estimado (Billing console): $
- Incidencias: ninguna / detalle
- Tasa de exito del dia: %
```

Metrica de cierre: tasa de exito acumulada >= 90% o activacion de Plan B (tarea 21).

## Despliegue continuo

El workflow `.github/workflows/ci.yml` ejecuta tests, `terraform fmt -check`, `terraform validate` y el build del frontend. El workflow `.github/workflows/deploy.yml` (dispacho manual) empaqueta las Lambdas y corre `terraform plan` y `apply` con `-var-file=terraform.<ambiente>.tfvars`; requiere el secreto `AWS_DEPLOY_ROLE_ARN` y la variable `AWS_REGION`, y un archivo `infra/terraform.prod.tfvars` para `prod`. El despliegue de `prod` solo se ejecuta cuando el gate de F4 lo autorice.

## Rollback

Si algo sale mal: `terraform -chdir=infra destroy` elimina todo lo creado (S3 Bronze incluido: los datos de la corrida se perderian; decidir antes de destruir). Costo de un ambiente detenido sin destruir: ~0.50-1 USD/mes (S3 y logs), alternativa a destroy si se quiere pausar.
