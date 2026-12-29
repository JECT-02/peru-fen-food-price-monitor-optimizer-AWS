# Runbook de despliegue F0 (`dev`)

Comandos exactos en orden de ejecucion para las tareas de `tasks_fase2.md`. Cada paso que toca AWS requiere aprobacion previa del usuario. Estado actual: credenciales en `.env` listas para cargar con el script; pasos 2 en adelante requieren cuenta AWS con permisos.

## Paso 0. Credenciales (solo usuario)

1. Consola AWS -> IAM -> usuario de Terraform -> Security credentials -> Create access key.
2. Llenar en `.env`: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` (y `AWS_SESSION_TOKEN` solo si son llaves temporales).
3. Verificacion: `. .\scripts\cargar_env.ps1` (debe decir "Credenciales de .env cargadas") y `aws sts get-caller-identity` (debe devolver el ARN del usuario).

## Paso 0b. Estado remoto de Terraform (una vez por cuenta)

El backend `s3` esta configurado en `infra/providers.tf` y requiere un bucket de estado versionado y cifrado, fuera del propio estado de Terraform:

```
aws s3api create-bucket --bucket fen-monitor-tfstate-<cuenta> --region us-east-1
aws s3api put-bucket-versioning --bucket fen-monitor-tfstate-<cuenta> --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket fen-monitor-tfstate-<cuenta> --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
```

En GitHub, configurar la variable `TF_STATE_BUCKET` con el nombre del bucket y `AWS_REGION=us-east-1`; el workflow `.github/workflows/deploy.yml` los usa en `terraform init -backend-config`. El bloqueo de estado usa `use_lockfile=true`.

## Paso 1. Plan (tarea 2)

```
. .\scripts\cargar_env.ps1
python scripts\build_zips.py
terraform -chdir=infra init -backend-config="bucket=<TF_STATE_BUCKET>" -backend-config="key=fen-monitor/dev/terraform.tfstate" -backend-config="region=us-east-1" -backend-config="use_lockfile=true"
terraform -chdir=infra plan -var-file=terraform.dev.tfvars
```

Revision punto por punto del plan antes de aprobar: 4 buckets S3 (bronze, staging, athena-resultados, recetario) con bloqueo publico y cifrado, 1 objeto `recetario.json` en el bucket de recetario, roles y politicas IAM separados (scrapers, silver, dataloader, catalogo_loader, chat, planes, stepfunctions), 7 log groups (retencion 14), 1 topico SNS + 1 suscripcion email, 1 Budget (10 USD), 1 guardrail de Bedrock con su version, 7 Lambdas (arm64, python3.12: scraper-vtex, scraper-sisap, silver, dynamodb-loader, planes, chat, catalogo-loader), 2 schedules, 1 API Gateway HTTP con autorizador JWT y rutas `/cuenta/*`, 1 workgroup Athena, 1 tabla DynamoDB, 1 User Pool de Cognito con alta administrativa y 1 app client sin secreto. Cero recursos que se deban reemplazar o destruir.

### Configuracion del limite de uso

En `dev` y `prod`, `ALPHA_AUTO = "1"` habilita el identificador anonimo del invitado: el frontend crea un UUID en `localStorage` y el backend guarda solo su SHA-256 en `ALPHA#{hash}` con los contadores de mensajes y tokens. El invitado no ingresa nombre ni apellido y sus datos no se persisten. `ALPHA_CODIGOS_HASH` queda vacio en la plantilla y permite el modo legado de codigos estaticos si se configura; para generar un hash se usa sha256 sin versionar el codigo en texto plano:

```
python -c "import hashlib; print(hashlib.sha256('ALPHA-XXXX-XXXX-XXXX'.strip().upper().encode()).hexdigest())"
```

Los limites configurables del invitado son `ALPHA_MAX_MENSAJES` (5 por defecto), `ALPHA_MAX_TOKENS` (40000 en dev y prod) y `QUOTA_TOKENS_DIARIA` (200000 por defecto). El tope diario global y el plan cache siguen siendo el control de costo de referencia para invitados y cuentas.

### Cuentas creadas solo por el titular

Cognito usa `allow_admin_create_user_only = true` (sin registro publico). Para crear una cuenta en `prod`:

```
python scripts/cuentas_admin.py crear --email correo@ejemplo.com --password "ClaveSegura123!" --user-pool-id <cognito_user_pool_id> --table fen-monitor-prod-serving
```

El script crea el usuario con contrasena permanente y sin enviar correo. Para borrar la cuenta, su perfil `USER#{sub}` y su historial `PLAN#{sub}#...`:

```
python scripts/cuentas_admin.py eliminar --email correo@ejemplo.com --user-pool-id <cognito_user_pool_id> --table fen-monitor-prod-serving
```

Las cuentas inician sesion con correo y contrasena (`USER_PASSWORD_AUTH`), no tienen limite de mensajes ni tokens por usuario y conservan el tope diario global y el throttling. La conversacion nunca se guarda. Los datos de perfil e historial solo se escriben con el token JWT valido del propio sujeto.

## Paso 2. Apply (tarea 3, con visto bueno)

```
terraform -chdir=infra apply -var-file=terraform.dev.tfvars
```

Verificaciones posteriores: outputs (`bronze_bucket`, `sns_topic_arn`, `lambda_vtex`, `lambda_sisap`, `param_root`, `api_endpoint`, `frontend_domain`, `guardrail_id`, `guardrail_version`); confirmar el email de suscripcion SNS que llega a jhon.cruz.t@uni.pe (tarea 5); Budget visible en consola Billing (tarea 9); confirmar que `s3://fen-monitor-dev-recetario/recetario.json` existe.

## Paso 3. Lambdas (tareas 6-8)

```
python scripts\build_zips.py
terraform -chdir=infra apply -var-file=terraform.dev.tfvars
```

Verificaciones: `aws lambda get-function --function-name fen-monitor-dev-scraper-vtex` (architectures arm64, timeout 900, runtime python3.12), igual para scraper-sisap; `aws lambda get-function --function-name fen-monitor-dev-chat` debe incluir `pulp` y `highspy` en el ZIP; `aws ssm get-parameters-by-path --path /fen-monitor/dev --recursive` (24 llaves con `ALPHA_CODIGOS_HASH`; 23 si se usa la plantilla con el valor vacio).

## Paso 3b. Lakehouse Athena

No hay SQL manual de arranque: la primera corrida del pipeline ejecuta de forma idempotente los `CREATE TABLE IF NOT EXISTS` de `sql/silver_precios_ddl.sql`, `sql/silver_mayorista_ddl.sql`, `sql/gold_ddl.sql`, `sql/mapeo_mayorista_ddl.sql`, `sql/staging_precios_ddl.sql` y `sql/staging_mayorista_ddl.sql`, con las particiones de staging reparadas con `MSCK REPAIR TABLE` en cada corrida. El mapeo mayorista (`sql/mapeo_mayorista.sql`) se fusiona con `MERGE` en cada corrida y el catalogo nutricional (`NUTRI#`) se carga automaticamente con la Lambda `catalogo-loader` dentro de Step Functions. El unico mantenimiento manual es `sql/mantenimiento_iceberg.sql` (`OPTIMIZE` y `VACUUM`) ejecutado periodicamente en el workgroup del ambiente hasta que el volumen justifique programarlo.

El workgroup `fen-monitor-dev` conserva el limite de escaneo de 100 MB por consulta; las tablas Iceberg se ubican bajo `s3://fen-monitor-dev-athena-resultados/warehouse/` y staging bajo `s3://fen-monitor-dev-staging/staging/`.

## Paso 3c. Frontend en Amplify

El recurso `aws_amplify_app` (`infra/amplify.tf`) crea la app con el build spec de Next.js export estatico y conecta el repositorio cuando `github_access_token` tiene valor en `terraform.tfvars`; sin token la app queda creada y la conexion se hace luego. La rama `main` se publica en el output `frontend_domain` y el CORS de la API apunta al dominio de Amplify automaticamente. Pendientes manuales de la ventana: habilitar `deepseek.v3.2` en Bedrock Model access y confirmar la suscripcion SNS desde el correo de `alert_email`.

## Paso 4. Validacion manual (tareas 10-13)

```
aws lambda invoke --function-name fen-monitor-dev-scraper-vtex out_vtex.json
aws lambda invoke --function-name fen-monitor-dev-scraper-sisap out_sisap.json
```

Verificar en `out_*.json` el resumen (escritos vs fallos y descartados) y en Bronze: `aws s3 ls s3://fen-monitor-dev-bronze/bronze/ --recursive` (rutas `bronze/vtex-{tienda}/year=/...` y `bronze/sisap-{mercado}/...`). Revisar logs CloudWatch de cada funcion. Verificar consumo registrado en Billing. Para el flujo conversacional, probar `POST /conversacion` y `POST /planes` con un trigger valido y revisar que el plan devuelva menu con pasos y que la segunda llamada use cache.

## Paso 5. Corrida de 7 dias (tareas 15-18)

Los schedules quedan activos tras el apply. Registro diario en `docs/bitacora.md` con esta plantilla:

```
## Dia N (fecha). Corrida F0

- VTEX: ejecuciones 2 | objetos escritos | fallos | descartados | latencia media | bloqueos (codigos http)
- SISAP: ejecuciones 2 | objetos escritos | fallos | descartados | latencia media
- Costo acumulado estimado (Billing console): $
- Incidencias: ninguna / detalle
- Tasa de exito del dia: %
```

Metrica de cierre: tasa de exito acumulada >= 90% o activacion de Plan B (tarea 21).

## Despliegue continuo

El workflow `.github/workflows/ci.yml` ejecuta tests, `terraform fmt -check`, `terraform validate` y el build del frontend. El workflow `.github/workflows/deploy.yml` (disparo manual) empaqueta las Lambdas y corre `terraform init -backend-config` con estado remoto S3, `terraform plan` y `apply` con `-var-file=terraform.<ambiente>.tfvars`; requiere el secreto `AWS_DEPLOY_ROLE_ARN`, la variable `AWS_REGION`, la variable `TF_STATE_BUCKET` y los archivos `infra/terraform.dev.tfvars` y `infra/terraform.prod.tfvars`. El despliegue de `prod` solo se ejecuta cuando el gate de F4 lo autorice.

## Rollback

Si algo sale mal: `terraform -chdir=infra destroy -var-file=terraform.dev.tfvars` elimina todo lo creado (S3 Bronze incluido: los datos de la corrida se perderian; decidir antes de destruir). El bucket de estado remoto se conserva fuera del destroy. Costo de un ambiente detenido sin destruir: ~0.50-1 USD/mes (S3 y logs), alternativa a destroy si se quiere pausar.
