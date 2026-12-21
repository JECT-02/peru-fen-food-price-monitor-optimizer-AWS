# Tasks de la fase 1

Rama de trabajo: `fase1` (a crear desde `main`). Corresponde a F0 del roadmap de `Architecture.md`: entorno `dev` en Terraform, 2 Lambdas ZIP y corrida real de 7 dias. Criterio de avance: tasa de exito >= 90% o Plan B definido.

Restricciones permanentes de `AGENTS.md` que aplican a todas las tareas: sin VPC ni NAT, sin Glue Data Quality ni Spark, sin ECR a menos que un Lambda no quepa en el limite ZIP (y con ADR), ZIP como unico empaquetado en esta fase, arquitectura arm64/x86 fijada en variable, Logs 14 dias, Budgets a 10 USD antes de desplegar Lambdas, infraestructura solo con Terraform (sin cambios manuales por consola).

## A. Preparacion documental (sin tocar AWS)

- [ ] 1. Revisar `robots.txt` y terminos de uso de Plaza Vea, Wong, Metro, Vivanda y SISAP; registrar evidencia y conclusion por fuente en `docs/fuentes_legal.md`. Requisito del plan antes de ingerir desde IPs de AWS.
- [ ] 2. Verificar las condiciones vigentes del free tier de Amplify en la cuenta (entregable F0). Lectura en consola de facturacion; sin crear nada.
- [ ] 3. Identificar las tablas CENAN/INS y el estado de su licencia; dejarlo registrado como item abierto de F0 si la verificacion formal requiere tiempo.

## B. Terraform `dev` (provisionamiento; `plan` revisado antes de cualquier `apply`)

- [ ] 4. Estructura de Terraform: proveedor con region por variable, tags de proyecto/entorno, decision documentada del backend del state (local por defecto para el MVP).
- [ ] 5. Variables de Terraform: region, proyecto, entorno, email de alertas, arquitectura de Lambda. Valores en `terraform.tfvars` (no versionado).
- [ ] 6. Bucket S3 Bronze: cifrado, prefijo `bronze/{source}/year=/month=/day=/hour=/`.
- [ ] 7. IAM de menor privilegio para las 2 funciones: `s3:PutObject` en Bronze, CloudWatch Logs, `sns:Publish`.
- [ ] 8. Grupo de Logs con retencion de 14 dias.
- [ ] 9. Topico SNS de alertas + suscripcion por email (requiere confirmacion del usuario desde su correo).
- [ ] 10. AWS Budgets con alerta a 10 USD desde el dia uno.
- [ ] 11. `terraform plan` revisado punto por punto antes del primer `apply`.

## C. Lambdas ZIP

- [ ] 12. Handler Lambda del scraper VTEX reutilizando `src/catalogo.py` y la logica de `src/ingesta.py`; escritura del response crudo + metadatos a Bronze con la ruta del plan.
- [ ] 13. Handler Lambda del scraper SISAP reutilizando `src/sisap.py`; misma escritura a Bronze.
- [ ] 14. Parametros de configuracion de las funciones en Parameter Store (las variables `INGESTA_*` y `SISAP_*` ya definidas en `.env.example`); sin secretos.
- [ ] 15. Empaquetado ZIP, verificacion del limite de 250 MB sin comprimir (incluyendo capas), arquitectura fijada en build y funcion.

## D. Scheduler y corrida de 7 dias

- [ ] 16. EventBridge Scheduler: 2 reglas cron `10:00` y `02:00` UTC (05:00 y 21:00 Lima) apuntando a las 2 funciones.
- [ ] 17. Ejecucion manual de cada Lambda y verificacion de objetos en Bronze (hash y metadatos presentes).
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
