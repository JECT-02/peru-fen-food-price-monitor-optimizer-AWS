# Tasks de la fase 2

Rama de trabajo: `f0/dev-deployment` (creada desde `main`). Corresponde al **cierre de F0** del roadmap de `Architecture.md`: despliegue controlado del entorno `dev`, corrida real de 7 dias y entregables pendientes de F0.

**Decision operativa del usuario (2026-12-20):** el despliegue en AWS se difiere hasta que TODAS las fases esten implementadas al 100% en teorico. No habra bloqueantes de despliegue intermedios: primero el proyecto completo funcionando localmente, despues una unica ventana de despliegue (aplicar, capturar logs, mitigar). Las tareas de esta fase (plan, apply, corrida de 7 dias) se ejecutaran en esa ventana final y sus credenciales viviran en `.env` cuando toque.

Regla de la fase (acordada con el usuario): nada se ejecuta contra AWS sin aprobacion explicita del usuario para ese paso. `plan` se revisa punto por punto antes de `apply`; `apply` solo con visto bueno.

Criterio de avance de F0: tasa de exito >= 90% sostenida 7 dias, o Plan B definido. **F1 (solver MILP) no arranca hasta cumplir este criterio** (phase gating de `AGENTS.md`).

Estado heredado de fase 1: Terraform escrito en `infra/` (sin init/plan/apply), handlers de Bronze listos, ZIPs verificados (3.9 MB), Vivanda excluida por robots, `terraform.tfvars` local llenado (us-east-1, fen-monitor, dev, email de alertas).

## A. Despliegue controlado (solo con aprobacion del usuario)

- [ ] 1. `terraform init` en `infra/` (descarga el proveedor AWS; no crea recursos).
- [ ] 2. `terraform plan` y revision punto por punto con el usuario: nombre del bucket, IAM (acciones y recursos), retencion de logs, SNS, Budgets a 10 USD, 7 Lambdas con arquitectura arm64, 2 schedules cron 10:00/02:00 UTC y 20 parametros SSM. Las credenciales se cargan de `.env` (llaves `AWS_*`, vacias hasta que el usuario las llene) con `. .\scripts\cargar_env.ps1`; el loader rechaza ejecutar con llaves vacias y no usa nunca el archivo `~/.aws` placeholder.
- [ ] 3. `apply` con visto bueno explicito del usuario.
- [ ] 4. Verificacion de outputs: bucket Bronze, ARN de SNS, nombres de las funciones, raiz de Parameter Store.
- [ ] 5. Confirmacion de la suscripcion SNS desde jhon.cruz.t@uni.pe (email de AWS que llega al aplicar). Solo el usuario.

## B. Despliegue de las Lambdas

- [ ] 6. Reconstruir los ZIPs con `scripts/build_zips.py` (los dist/ no se versionan).
- [ ] 7. `terraform apply` de las funciones con los ZIPs; verificacion en consola/CLI de: runtime python3.12, arquitectura arm64, timeout (900 s VTEX / 300 s SISAP), env vars (PARAM_ROOT, BRONZE_BUCKET).
- [ ] 8. Verificar Parameter Store: las 12 llaves bajo `/fen-monitor/dev/` con sus valores.
- [ ] 9. Verificar que el Budget de 10 USD esta activo antes de la primera ejecucion.

## C. Validacion funcional (ejecucion manual, sin schedules activos todavia)

- [ ] 10. Invocacion manual del scraper VTEX (una sola corrida) y verificacion en Bronze: objetos en `bronze/vtex-{tienda}/year=/month=/day=/hour=/`, hash en metadatos, contenido JSON intacto.
- [ ] 11. Invocacion manual del scraper SISAP y verificacion igual en `bronze/sisap-{mercado}/`.
- [ ] 12. Revisar logs CloudWatch de ambas corridas: errores, duracion, conteo de escrituras vs fallos.
- [ ] 13. Confirmar que el Budget registro consumo (o que el alerta no disparo indebidamente).
- [ ] 14. Si algo falla: corregir en la rama, re-build, re-apply (con aprobacion de cada apply), y repetir 10-12.

## D. Activacion de la corrida de 7 dias

- [ ] 15. Verificar los 2 schedules (10:00 y 02:00 UTC) que invocan el pipeline de Step Functions y que apuntan a las funciones correctas.
- [ ] 16. Dejar correr 7 dias completos con revision diaria: entrada en `docs/bitacora.md` por dia con: ejecuciones programadas vs ejecutadas, tasa de exito, bloqueos (429/403), latencia media, objetos escritos, mensajes SNS recibidos.
- [ ] 17. Monitoreo manual del costo en Billing console cada 2 dias (sin dashboard custom, regla del plan). Solo el usuario (o reporte compartido).

## E. Entregables pendientes de F0 (en paralelo, sin costo)

- [ ] 18. Verificar condiciones del free tier de Amplify en la consola de facturacion (solo el usuario) y registrar el resultado en `docs/`.
- [ ] 19. Confirmar la estimacion de costo con el AWS Pricing Calculator con los recursos reales desplegados y ajustar `Architecture.md` si difiere.
- [ ] 20. Seguimiento del item abierto: verificacion formal de la licencia de las tablas CENAN/INS (bloquea F1, no F0).

## F. Cierre de F0

- [ ] 21. Dia 7: calcular tasa de exito total. Si >= 90%: F0 cumple criterio. Si < 90%: activar decision de Plan B (documentar opcion elegida y costo).
- [ ] 22. Registrar ADRs en `Architecture.md` por cualquier desviacion detectada durante el despliegue.
- [ ] 23. Crear el backlog de F1 (solver MILP en ZIP Lambda: PuLP + highspy, tolerancias 90-110%, caso infactible, perfiles, tests del plan) para la siguiente rama.
- [ ] 24. Merge de `fase2` a `main` con el criterio de avance documentado.

## Puntos que solo el usuario puede ejecutar o aprobar

- Aprobar el `terraform plan` (paso 2) y cada `apply` posterior.
- Confirmar la suscripcion SNS desde su correo (paso 5).
- Revision de Billing console para el monitoreo de costo (pasos 13 y 17).
- Verificacion del free tier de Amplify (paso 18).
