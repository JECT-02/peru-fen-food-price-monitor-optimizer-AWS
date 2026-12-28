# Errores vigentes en `main` (`e16619a`)

Revisión posterior al PR #36: solo se listan errores que permanecen en el repositorio actual.

## 1. Bloqueante

1. El rol IAM de la Lambda `chat` no permite `dynamodb:GetItem`, aunque el nuevo control de tokens y alpha lo invoca en cada turno.
   - Evidencia: `infra/producto.tf:82-86` solo concede `dynamodb:UpdateItem` al rol `chat`. `src/chat_intake.py:250-255` llama a `tokens_globales_disponibles()` y `tokens_alpha_disponibles()`, que ejecutan `tabla.get_item()` en `src/quota.py:67-70, 101-118`. En el despliegue, `QUOTA_TOKENS_DIARIA` tiene valor por defecto `200000` (`infra/producto.tf:27`), por lo que `tokens_globales_disponibles()` siempre consulta `QUOTA#{fecha}`.
   - Efecto: en AWS, `POST /conversacion` responderá con `AccessDenied` al intentar leer el contador de tokens antes de invocar Bedrock. Los tests usan tablas DynamoDB falsas que no aplican IAM, por lo que no lo detectan.

## 2. Errores altos

2. La validación de seguimiento del chat rechaza respuestas numéricas y seguimientos breves válidos después de que el asistente pide datos.
   - Evidencia: `src/guardrails.py:62-73` define `TEMAS_SEGUIMIENTO` sin términos como `datos`, `plan`, `recomiendas` y `AFIRMACION_CORTA` solo acepta afirmaciones textuales; `es_seguimiento_dieta()` (`src/guardrails.py:142-149`) ya no acepta dígitos. En `src/guardrails.py:274-279`, si el mensaje actual no tiene tema de dieta, exige `tema_de_dieta(historial)` y `es_seguimiento_dieta(mensaje)`.
   - Verificación: con estado `{"mensajes":[{"role":"user","content":"quiero una dieta"},{"role":"assistant","content":"Cuantos anos tienes?"}]}`, `validar_entrada_chat()` devuelve `ok: false`, motivo `fuera_de_tema`, para `"30"`, `"35"`, `"70"`, `"170"`, `"dame mas datos"` y `"que me recomiendas"`; solo pasan si incluyen una palabra clave como `"35 anos"` o `"70 kg"`.
   - Efecto: el flujo conversacional normal se rompe cuando el asistente pregunta edad, peso o estatura y el usuario responde con el número a secas o con un seguimiento corto; el mensaje no llega al modelo y la conversación no puede completar el trigger.

## 3. Errores medios

3. El modo alpha no tiene configuración operativa documentada ni aparece en los tfvars de ejemplo o del proyecto: `ALPHA_CODIGOS_HASH` queda vacío por defecto y el modo alpha permanece inactivo.
   - Evidencia: `infra/producto.tf` lee `ALPHA_CODIGOS_HASH = lookup(var.config, "ALPHA_CODIGOS_HASH", "")`; `infra/terraform.dev.tfvars`, `infra/terraform.prod.tfvars` e `infra/terraform.tfvars.example` no definen esa clave (solo agregan `ALPHA_MAX_MENSAJES`, `ALPHA_MAX_TOKENS` y `QUOTA_TOKENS_DIARIA`). `docs/despliegue_f0.md:32` enumera 23 parámetros SSM, sin `ALPHA_CODIGOS_HASH`, y no hay instrucción para generar o cargar los hashes SHA-256 de los códigos.
   - Efecto: `src/quota.py:55-58` devuelve `{"ok": True, "hash": None, "activo": False}` mientras la lista esté vacía; un despliegue hecho solo con los archivos versionados no activa la invitación alpha ni sus límites por código. Para activarlo hay que editar manualmente `config`, sin procedimiento registrado en el runbook.

4. El contador de mensajes alpha se incrementa antes de comprobar el cupo diario global; un rechazo por cupo consume igualmente un mensaje de la prueba alpha.
   - Evidencia: `src/chat_intake.py:258-266` ejecuta primero `consumir_mensaje_alpha()` (que hace `ADD mensajes :uno` en `ALPHA#{hash}` en `src/quota.py:82-98`) y solo después llama `contador_quota()`. Si `contador_quota()` devuelve `False`, el handler responde `"cupo diario agotado"` pero el mensaje alpha ya quedó contabilizado y no se revierte. Lo mismo ocurre si la invocación posterior a Bedrock falla por excepción.
   - Efecto: el usuario puede perder uno de sus cinco mensajes alpha sin haber recibido respuesta del modelo; el tope de la invitación se agota antes de tiempo.

5. `extraer_uso_tokens()` lanza `OverflowError` ante un valor de tokens no finito y descarta valores numéricos en formato texto.
   - Evidencia: `src/quota.py:121-140` acepta cualquier `int`/`float` no booleano y `>= 0`, pero no comprueba `math.isfinite` antes de `int(dato)`. `extraer_uso_tokens({"usage": {"input_tokens": float("inf")}})` termina con `OverflowError: cannot convert float infinity to integer`; `{"input_tokens": "10"}` se interpreta como `0`.
   - Efecto: una respuesta de Bedrock con un campo de uso anómalo puede tumbar el procesamiento del turno después de la llamada al modelo, y un valor numérico serializado como texto deja de contabilizarse para el cupo de tokens.

## 4. Error menor

6. En el planificador, un rechazo 403 del código alpha durante la revisión del trigger se muestra con el mensaje genérico de error de conexión/servidor.
   - Evidencia: `frontend/app/planificador/page.tsx:181-200` (`revisarTrigger`) solo trata de forma especial el estado 400; ante `403` lanza la excepción y muestra `"No fue posible revisar los datos con el servidor. Intenta de nuevo."`, aunque el backend devuelve `{"error": "codigo alpha requerido"}` o `"codigo alpha invalido"` (`src/api_planes.py:475-478`). En cambio, `solicitarPlan()` sí lee `detalle.error` para 403 (`frontend/app/planificador/page.tsx:221-235`).
   - Efecto: si el código alpha falta o es inválido al pulsar una tarjeta de objetivo o al revisar el trigger, el usuario no ve el motivo real del rechazo y no sabe que debe corregir el código.

## 5. Estado de correccion (rama `fix/auditoria-pr36`)

Los 6 puntos fueron corregidos en la rama `fix/auditoria-pr36`.

1. El rol IAM de la Lambda `chat` ahora incluye `dynamodb:GetItem` ademas de `dynamodb:UpdateItem`; prueba de contrato agregada en `tests/test_infra_contratos.py`.
2. `guardrails.py` acepta respuestas numericas y seguimientos breves cuando el ultimo mensaje del asistente pide datos, sin reintroducir la aceptacion generica de digitos; siguen rechazados los mensajes fuera de tema aun con historial de dieta. Pruebas de regresion agregadas.
3. `ALPHA_CODIGOS_HASH` aparece en los tfvars de ejemplo, dev y prod (con un hash generado en dev y prod), `infra/parameters.tf` omite valores vacios en SSM y `docs/despliegue_f0.md` documenta la generacion de hashes SHA-256, la rotacion y los limites configurables.
4. El cupo diario global se comprueba antes de consumir el mensaje alpha y, si la invocacion a Bedrock lanza una excepcion, el mensaje alpha se devuelve; pruebas de regresion agregadas.
5. `extraer_uso_tokens()` usa `math.isfinite`, ignora valores no finitos o negativos y acepta numeros serializados como texto; pruebas agregadas para `inf`, `NaN`, texto y variantes de campos.
6. `revisarTrigger()` en el planificador muestra el error real del backend ante un 403 alpha en lugar del mensaje generico; prueba de contrato agregada.

Verificacion local: `python -m pytest -q` 332 passed, 36 subtests passed; `npm run build` OK; `terraform fmt -recursive infra` y `terraform -chdir=infra validate` OK.
