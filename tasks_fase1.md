# Tasks de la fase 1

Rama de trabajo: `fase1` (a crear desde `main`). Corresponde a F0 del roadmap de `Architecture.md`: entorno `dev` en Terraform, 2 Lambdas ZIP y corrida real de 7 dias. Criterio de avance: tasa de exito >= 90% o Plan B definido.

Restricciones permanentes de `AGENTS.md` que aplican a todas las tareas: sin VPC ni NAT, sin Glue Data Quality ni Spark, sin ECR a menos que un Lambda no quepa en el limite ZIP (y con ADR), ZIP como unico empaquetado en esta fase, arquitectura arm64/x86 fijada en variable, Logs 14 dias, Budgets a 10 USD antes de desplegar Lambdas, infraestructura solo con Terraform (sin cambios manuales por consola).

## A. Preparacion documental (sin tocar AWS)

- [x] 1. Revisar `robots.txt` y terminos de uso de Plaza Vea, Wong, Metro, Vivanda y SISAP; registrar evidencia y conclusion por fuente en `docs/fuentes_legal.md`. Requisito del plan antes de ingerir desde IPs de AWS. Resultado: Vivanda excluida (`Disallow: /` en su host VTEX); Pendiente la lectura completa de terminos de uso de cada cadena.
- [ ] 2. Verificar las condiciones vigentes del free tier de Amplify en la cuenta (entregable F0). Lectura en consola de facturacion; sin crear nada. (Solo el usuario).
- [x] 3. Identificar las tablas CENAN/INS y el estado de su licencia; registrado como item abierto de F0 en `docs/fuentes_legal.md` (la verificacion formal faltante bloquea F1, no F0).

## B. Terraform `dev` (provisionamiento; `plan` revisado antes de cualquier `apply`)

- [x] 4. Estructura de Terraform: proveedor con region por variable, tags de proyecto/entorno, backend de state local por defecto (decision documentada en `infra/providers.tf`).
- [x] 5. Variables de Terraform: region, proyecto, entorno, email de alertas, arquitectura de Lambda, mapa `config` de ingesta. Valores en `terraform.tfvars` (no versionado; ejemplo en `terraform.tfvars.example`).
- [x] 6. Bucket S3 Bronze: cifrado AES256, bloqueo de acceso publico, prefijo `bronze/{source}/...` aplicado por el scraper.
- [x] 7. IAM de menor privilegio para las 2 funciones: `s3:PutObject` en Bronze, CloudWatch Logs, `sns:Publish`, `ssm:GetParameter*`.
- [x] 8. Grupo de Logs con retencion de 14 dias.
- [x] 9. Topico SNS de alertas + suscripcion por email (requiere confirmacion del usuario desde su correo).
- [x] 10. AWS Budgets con alerta a 10 USD desde el dia uno.
- [ ] 11. `terraform plan` revisado punto por punto antes del primer `apply`. (Pendiente: requiere aprobacion del usuario y despues `terraform init`; nada ejecutado aun).

## C. Lambdas ZIP

- [x] 12. Handler Lambda del scraper VTEX reutilizando `src/catalogo.py` y `src/vtex_core.py`; escritura del response crudo + metadatos a Bronze con la ruta del plan.
- [x] 13. Handler Lambda del scraper SISAP reutilizando `src/sisap_core.py`; misma escritura a Bronze.
- [x] 14. Parametros de configuracion de las funciones en Parameter Store (llaves `INGESTA_*` y `SISAP_*` bajo `/proyecto/entorno/`); los handlers los leen en el arranque; sin secretos.
- [x] 15. Empaquetado ZIP, verificacion del limite de 250 MB sin comprimir (3.9 MB actual), arquitectura fijada en `terraform.tfvars` (arm64) y en la funcion.

## D. Scheduler y corrida de 7 dias

- [ ] 16. EventBridge Scheduler: 2 reglas cron `10:00` y `02:00` UTC (05:00 y 21:00 Lima) apuntando a las 2 funciones. (Terraform escrito en `infra/scheduler.tf`; pendiente de `apply`).
- [ ] 17. Ejecucion manual de cada Lambda y verificacion de objetos en Bronze (hash y metadatos presentes). (Pendiente de despliegue aprobado).
- [ ] 18. Corrida real de 7 dias con entrada diaria en `docs/bitacora.md`: consultas, exitos, bloqueos, latencias y objetos escritos.
- [ ] 19. Al dia 7: evaluacion del criterio de avance (>= 90% o Plan B), decision documentada.

## E. Cierre de la fase

- [ ] 20. Confirmar la estimacion de costo (0.50-3 USD/mes) con el AWS Pricing Calculator y ajustar `Architecture.md` si difiere.
- [ ] 21. Desviaciones detectadas: registrarlas como ADR en `Architecture.md` y reportarlas al usuario.
- [ ] 22. Merge de `fase1` a `main` con el criterio de avance cumplido.

## Puntos que solo el usuario puede ejecutar

- Confirmar la region (propuesta: us-east-1 por disponibilidad de Bedrock en F3).
- Confirmar la suscripcion al topico SNS desde su correo.
- Aprobar el `terraform plan` antes del primer `apply` (regla acordada: sin despliegues sin visto bueno).
