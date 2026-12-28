# Errores vigentes en `main` (`208f355`)

Revisión posterior al PR #37: solo se listan errores que permanecen en el repositorio actual.

## 1. Errores altos

1. La lista blanca de tema dieta sigue rechazando mensajes benignos de planificación, precios y presupuesto.
   - Evidencia: `src/guardrails.py:51-60` (`FRASES_DIETA`) solo reconoce `quiero ... plan`, `mi/del/el plan` y variantes de `plan semanal`; `tema_de_dieta()` (`src/guardrails.py:145-155`) exige al menos dos términos de `TEMAS_CONTEXTO`, donde `precios` y `presupuesto` están aislados salvo que aparezcan en una frase específica.
   - Verificación: `tema_de_dieta()` devuelve `False` para `"Necesito un plan"`, `"Dame un plan"`, `"Hazme un plan"`, `"Armame un plan"`, `"Quiero saber precios"`, `"Que precios hay"`, `"Necesito ayuda con el presupuesto"` y `"Quiero ver la historia de precios"`.
   - Efecto: el chat responde con la negativa fija de fuera de alcance sin llamar al modelo a usuarios que piden un plan o consultan precios/presupuesto, ámbitos que `Architecture.md` 5 (Layer 1) incluye explícitamente en la lista blanca.

2. El reconocimiento de respuestas de seguimiento depende de una redacción muy estrecha del mensaje del asistente y de que el usuario escriba el número sin unidad adjunta.
   - Evidencia: `src/guardrails.py:90` (`RESPUESTA_NUMERICA`) solo acepta dígitos, espacios y signos (`[\d\s.,/;]+`), por lo que `"70kg"` no es una respuesta numérica. `_ultimo_asistente_pide_datos()` (`src/guardrails.py:171-185`) solo acepta como pregunta datos si el último mensaje del asistente contiene `?` o los verbos `dime|indica|cuentame|senala|necesito` con límite de palabra; `"Indicame tu peso"` no coincide con `\bindica\b` y no tiene signo de interrogación. `TEMAS_SEGUIMIENTO` (`src/guardrails.py:62-69`) tampoco incluye `hombre`.
   - Verificación: con historial que contiene `"quiero una dieta"` y un mensaje del asistente `"Indicame tu peso"`, `validar_entrada_chat("70", estado)` devuelve `fuera_de_tema`; con `"Cuantos anos tienes?"`, `"70kg"` devuelve `fuera_de_tema`; `"hombre"` también se rechaza.
   - Efecto: aunque el asistente esté pidiendo edad, peso, estatura o sexo, respuestas comunes como `"70kg"`, `"Indicame tu peso"` seguido de `"70"`, o `"hombre"` no llegan al modelo y bloquean la recolección del trigger.

## 2. Errores medios

3. Los contadores de la prueba alpha y del cupo diario tienen efectos laterales en solicitudes rechazadas o fallidas.
   - Evidencia: `src/quota.py:83-99` (`consumir_mensaje_alpha`) hace `ADD mensajes :uno` antes de comprobar el límite, por lo que cada intento posterior al límite sigue incrementando el contador; verificado con límite 1: tres llamadas devuelven `True, False, False` y dejan `mensajes = 3`. En `src/chat_intake.py:259-267`, `contador_quota()` incrementa `generados` antes de `consumir_mensaje_alpha()`; si la cuota alpha rechaza el mensaje, el cupo diario global ya quedó consumido. En `src/chat_intake.py:283-295`, si Bedrock lanza una excepción se llama `devolver_mensaje_alpha()` para restar el mensaje alpha (`src/quota.py:102-109`), pero no se revierte el incremento de `generados` en `QUOTA#{fecha}`.
   - Efecto: los rechazos por límite alpha agotan el cupo diario global sin haber llamado a Bedrock, y los fallos de Bedrock consumen cupo global y dejan contadores alpha desincronizados.

4. El runbook declara 24 parámetros SSM cuando `ALPHA_CODIGOS_HASH` está configurado, pero la plantilla versionada produce 23 porque el parámetro vacío se filtra.
   - Evidencia: `infra/terraform.tfvars.example:32` define `ALPHA_CODIGOS_HASH = ""`; `infra/parameters.tf:2-4` excluye de `aws_ssm_parameter.config` todo valor cuyo `trimspace` sea vacío; `docs/despliegue_f0.md:32` y `:59` afirman 24 parámetros SSM con `ALPHA_CODIGOS_HASH`. En `terraform.dev.tfvars` y `terraform.prod.tfvars` el hash no está vacío, por lo que allí sí se crean 24.
   - Efecto: seguir la plantilla de ejemplo deja 23 parámetros y el modo alpha inactivo, mientras la verificación del runbook espera 24 claves; el conteo y la activación dependen de qué archivo de variables se use.

5. `tokens_globales_disponibles()` y `tokens_alpha_disponibles()` leen los contadores con `int()` sin validar datos no numéricos ni negativos; un valor corrupto en DynamoDB rompe `/conversacion` y `/planes`.
   - Evidencia: `src/quota.py:111-118` y `101-108` hacen `int(item.get("tokens", 0) or 0)` sin `try` ni comprobación de rango. Si el ítem `QUOTA#{fecha}` o `ALPHA#{hash}` contiene `tokens` con texto no numérico (por ejemplo `"N/A"`), la excepción `ValueError` sube hasta el handler antes de llamar a Bedrock. Ocurre en ambos flujos: `src/chat_intake.py:250-255` y `src/api_planes.py:488-494`.
   - Efecto: un contador corrupto deja el chat y la generación de planes en error 500 en lugar de tratarlo como agotado o inválido.

## 3. Estado de correccion (rama `fix/auditoria-pr37`)

Los 5 puntos fueron corregidos en la rama `fix/auditoria-pr37`.

1. `guardrails.py` acepta planes pedidos con `Necesito/Dame/Hazme/Armame un plan` y consultas de `precios`/`presupuesto`; se mantiene el rechazo de `plan de negocios` y mensajes fuera de tema.
2. `RESPUESTA_NUMERICA` acepta unidades adjuntas (`70kg`, `1.70m`), `_ultimo_asistente_pide_datos()` reconoce `Indicame tu peso` y variantes, y `hombre` se suma a los terminos de seguimiento. Pruebas de regresion agregadas.
3. Los contadores alpha y diario ya no tienen efectos laterales: `consumir_mensaje_alpha()` no incrementa pasado el limite, `mensajes_alpha_disponibles()` evita consumir el cupo global cuando el codigo esta agotado y los fallos de Bedrock revierten tanto `ALPHA#{hash}` como `QUOTA#{fecha}`. Pruebas agregadas.
4. El runbook distingue 23 parametros SSM con la plantilla vacia y 24 en dev y prod con `ALPHA_CODIGOS_HASH` configurado.
5. `tokens_globales_disponibles()` y `tokens_alpha_disponibles()` tratan valores de tokens corruptos o negativos como cupo agotado sin lanzar excepciones; pruebas con `"N/A"` y `-5`.

Verificacion local: `python -m pytest -q` 336 passed, 49 subtests passed; `terraform fmt -recursive infra` y `terraform -chdir=infra validate` OK.
