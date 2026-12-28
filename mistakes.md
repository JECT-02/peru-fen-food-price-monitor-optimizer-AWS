# Errores vigentes en `main` (`d741b43`)

Auditoría del repositorio completo sobre `main` en `d741b43`. Se listan solo errores vigentes detectados en código, infraestructura, datos y frontend.

## 1. Errores altos

1. La lista blanca de tema dieta deja pasar mensajes claramente fuera de alcance cuando empiezan con saludo.
   - Evidencia: `src/guardrails.py:52-63` (`FRASES_DIETA`) contiene `^hola[,!\s]+(quiero|necesito|dame|arma|armar|haz)\s+(mi\s+|un\s+)?plan\b` (línea 57) y `^(hola|buenas...|buenos dias)[,!\s]+(quiero|necesito)\s+ayuda\b` (línea 62), ambas sin anclaje al final del mensaje. `tema_de_dieta()` (`src/guardrails.py:150-162`) devuelve `True` al primer acierto parcial.
   - Verificación: `tema_de_dieta()` y `validar_entrada_chat(..., {"mensajes": []})` devuelven `True`/`ok: true` para `"Hola, quiero un plan de negocios"`, `"Hola, quiero un plan de viaje"` y `"Buenas tardes, quiero ayuda para hackear"`.
   - Efecto: contenido fuera del ámbito de alimentación supera la capa determinista y llega a Bedrock, contra `Architecture.md` sección 5 (Layer 1) y sección 9 (ninguna solicitud fuera del ámbito llega al modelo sin la respuesta fija de alcance).

2. El validador acepta metas `kcal <=` con déficit de hasta 20 por ciento, pero el solver mantiene el piso mínimo en 90 por ciento y las vuelve infactibles.
   - Evidencia: `src/validador_trigger.py:94-97` limita `kcal <=` al piso `requerimientos["kcal"] * (1 - config["deficit_maximo_pct"])` (80 por ciento). En `src/solver.py:110-115`, para metas con operador `<=`, `piso_banda = TOLERANCIA_BAJA * requerimientos[nutriente]` (90 por ciento) salvo que el nutriente sea `carbohidrato` o `grasa` y tenga `piso_minimo`; `kcal` no tiene piso en `src/api_planes.py:77-84` (`derivar_pisos_y_techos` solo define piso para `carbohidrato` y `grasa`).
   - Verificación: para persona de 30 años, 70 kg, 170 cm, actividad moderada, `validar()` acepta `metas=[{"nutriente":"kcal","operador":"<=","valor":2150}]` con `valor_dia=2150`, pero `resolver()` con esos requerimientos devuelve `estado: infactible`; con `valor=2000` el validador lo ajusta a `2005.68` y el solver igual devuelve `infactible`. El caso es el mismo que `Architecture.md` describe como objetivo disponible `kcal <=` limitado al déficit máximo seguro.
   - Efecto: un objetivo válido de déficit calórico menor a 10 por ciento se rechaza como conflicto infactible en lugar de resolverse.

3. El rol IAM de `silver` no tiene `dynamodb:Query`, pero `registrar_presentacion()` consulta la tabla DynamoDB con `query()`.
   - Evidencia: `src/silver_lambda.py:420-421` invoca `registrar_presentacion(config, validos.to_dicts())` para cada tanda de filas VTEX válidas; `src/silver_lambda.py:495-524` ejecuta `tabla.query(...)` en la línea 507. La política `aws_iam_role_policy.silver` en `infra/iam.tf:81-84` solo concede `dynamodb:GetItem` y `dynamodb:PutItem`.
   - Efecto: en AWS real el Silver Lambda recibe `AccessDeniedException` al primer lote VTEX con filas válidas; la Lambda falla y el mapa de Step Functions enruta el fallo a `FalloPipeline`. `META#presentacion#{sku}` tampoco se escribe ni se detectan cambios de presentación. Las pruebas unitarias usan tablas falsas y no ejercitan IAM.

4. El validador de menú acepta ingredientes inventados que contienen subcadenas de abarrotes, porque `es_abarrote()` usa coincidencia por subcadena.
   - Evidencia: `src/validador_menu.py:7-15` define `ABARROTES` con `sal`, `caldo`, `canela`, `mostaza`, etc., y `es_abarrote(nombre)` hace `any(termino in nombre.lower() for termino in ABARROTES)`. En `src/validador_menu.py:103-108`, cualquier ingrediente que devuelva `True` se suma a `abarrotes_totales` y se acepta hasta `PESO_ABARROTE_MAX = 100` g sin validarlo contra la canasta.
   - Verificación: `validar_menu()` devuelve `valido: True` con una comida que contiene `"Arroz grano blanco": 1000` y `"salmon": 100`, `"salchicha": 100` o `"ensalada": 100`, pese a que esos ingredientes no están en la canasta ni son abarrotes.
   - Efecto: el modelo puede introducir alimentos inventados fuera del solver y el validador determinista los aprueba, contra `Architecture.md` sección 6 y la regla de que el modelo solo usa ingredientes del solver más abarrotes básicos.

5. Un `estado` malformado en `POST /conversacion` produce error 500 en la ruta de rechazo del guardrail.
   - Evidencia: `src/chat_intake.py:186-197` (`estado_conservado`) hace `(estado or {}).get("mensajes", [])` y luego itera `for m in mensajes`; `src/chat_intake.py:223-242` llama `estado_conservado(estado)` cuando `validar_entrada_chat()` devuelve `ok: False`, sin validar que `estado` sea un diccionario ni que `mensajes` sea iterable.
   - Verificación: invocar `handler()` con `{"mensaje":"quiero una dieta","estado":"abc"}` o con `estado: [1,2]` lanza `AttributeError: 'str' object has no attribute 'get'` / `'list' object has no attribute 'get'` después de registrar `guardrail_rechazo` por `estado_invalido`. Con `estado: {"mensajes": null}` falla al iterar `None`.
   - Efecto: una petición pública con cuerpo JSON válido pero `estado` incorrecto devuelve 500 en lugar de la respuesta controlada de estado inválido.

6. El bucket de presupuesto redondea al alza y puede entregar al solver un tope mayor que el presupuesto máximo declarado por el usuario.
   - Evidencia: `src/cache_planes.py:9-17` (`FACTOR_BUCKET = 0.07`, `bucket()` redondea al múltiplo de `paso` más cercano con `round`); `src/api_planes.py:515-516` calcula `presupuesto_bucket = bucket(presupuesto, FACTOR_BUCKET)` y `src/api_planes.py:578-580` pasa ese valor al solver; `src/api_planes.py:533-538` también bucketea el presupuesto para la clave de caché.
   - Verificación: `bucket(153, 0.07) == 154.0`, `bucket(200, 0.07) == 203.0` y `bucket(150, 0.07) == 147.0`. El test `tests/test_api_planes.py` línea 454 espera que el solver reciba `bucket(200.0, FACTOR_BUCKET)`.
   - Efecto: con presupuesto 153 o 200 soles, el solver puede elegir una canasta de hasta 154 o 203 soles; se incumple el tope máximo declarado y `Architecture.md` sección 5.

7. El factor de bucket de 7 por ciento puede dejar los requerimientos de una persona fuera de la banda 90-110 por ciento porque el solver usa el valor bucketeado.
   - Evidencia: `src/cache_planes.py:9-17` usa `FACTOR_BUCKET = 0.07` y redondeo al múltiplo más cercano; `src/api_planes.py:511-519` construye `requerimientos_bucket`, `metas_bucket` y `requerimientos_dia_bucket` con ese bucket y `src/api_planes.py:578-587` resuelve con esos valores. El redondeo puede desplazar hasta aproximadamente 3.5 por ciento el requerimiento usado por el solver: 90 por ciento del bucket puede ser 86.5 por ciento del requerimiento real y 110 por ciento del bucket puede superar 113 por ciento del real.
   - Verificación: `bucket(100, 0.07) == 98.0` (0.9*98/100 = 88.2 por ciento), `bucket(1965, 0.07) == 1960.0` (0.9*1960/1965 = 89.77 por ciento), `bucket(2000, 0.07) == 2030.0` (1.1*2030/2000 = 111.65 por ciento). El test `tests/test_api_planes.py:721-759` (`PruebasCacheDosPersonas`) relaja la comprobación con `margen = 1.0 - FACTOR_BUCKET / 2.0`, es decir acepta aproximadamente 86.9 por ciento del requerimiento de la persona B, por debajo del piso de 90 por ciento.
   - Efecto: dos personas del mismo bucket reciben el mismo plan, pero una de ellas puede quedar por debajo de 90 por ciento o por encima de 110 por ciento de su requerimiento real, contra `Architecture.md` secciones 5, 6.9 y 9.

8. La clave de caché colisiona una alergia con una exclusión del mismo texto aunque produzcan exclusiones distintas.
   - Evidencia: `src/api_planes.py:509-510` concatena `revision["alergias"]` y `revision["exclusiones"]` en una sola lista `alergias_total` y la pasa a `clave_plan()`; `src/cache_planes.py:159-162` (`token_alergias`) solo usa `bucket_alergia()` y no distingue si el término venía de alergias o exclusiones. Sin embargo, `src/api_planes.py:161-180` (`ids_excluidos`) aplica `expandir_alergia()` únicamente a alergias y a exclusiones solo comparación de subcadena normalizada (`src/cache_planes.py:113-119`).
   - Verificación: `clave_plan(..., alergias=("gluten",))` y `clave_plan(..., alergias=("gluten",))` producen la misma clave porque la API envía la lista combinada; `ids_excluidos(..., ("gluten",), ())` excluye `Fideos tallarin`, `Harina de trigo`, `Pan frances` y `Pan de molde`, mientras `ids_excluidos(..., (), ("gluten",))` no excluye ninguno.
   - Efecto: una solicitud con alergia a gluten puede calentar el caché y una solicitud posterior con exclusión de gluten recibe el mismo plan con alimentos con gluten; el plan cacheado también queda asociado a una restricción distinta.

9. Una solicitud a `/planes` con `narrar_alternativa` mayor que 0 en un cache miss devuelve la alternativa sin menú, sin `rango_costo` y sin guardar caché.
   - Evidencia: `src/api_planes.py:592-599` elige `canasta = dict(alternativas[narrada])`; cuando `narrada > 0`, `canasta["estado"]` es `"alternativa_1"` (o similar). `src/api_planes.py:610-614` solo calcula `rango_costo` si el estado empieza con `"optimo"`, y `src/api_planes.py:623-624` retorna inmediatamente si el estado no está en `("optimo", "optimo_sin_presupuesto")`, antes de `recetario_ambiente()`, `redactar_menu()` y `tabla.put_item()` (líneas 626-645).
   - Verificación: con caché vacío o expirado y cuerpo con `narrar_alternativa: 1`, la respuesta tiene `estado: "alternativa_1"`, no incluye `menu` ni `rango_costo` y no escribe `CACHE#`. El botón de reintentar narrativa del frontend envía de nuevo `narrar_alternativa` igual a `plan.narrada` y vuelve a caer en el mismo retorno temprano.
   - Efecto: el contrato de `POST /planes` para `narrar_alternativa` no genera narrativa ni cachea la alternativa cuando no hay caché previo; el frontend queda en un reintento que no avanza si el caché original expiró o no existe.

10. Los contadores de cupo y alpha no son exactos, no son atómicos y `/planes` no revierte el cupo cuando falla después de incrementarlo.
   - Evidencia: `src/quota.py:30-41` (`contador_quota`) ejecuta `ADD generados :uno` antes de comparar contra `limite` y devuelve `generados <= limite`; cuando devuelve `False` no resta el incremento. `src/quota.py:90-110` (`consumir_mensaje_alpha`) lee el item y luego hace `ADD` sin `ConditionExpression`, por lo que dos solicitudes concurrentes pueden superar el límite. `src/quota.py:141-160` y `src/quota.py:201-231` comprueban tokens antes de `invoke_model` y suman los tokens reales después, sin reserva ni condición atómica. En `src/api_planes.py:554-565`, `562-577` y `634-675` se incrementa `generados` antes de resolver, narrar o devolver un plan infactible, y no hay `try/finally` que llame `liberar_cuota_global()` si el solver, S3 o Bedrock lanzan una excepción.
   - Verificación: con límite 1, tres llamadas a `contador_quota()` devuelven `True, False, False` y dejan `generados = 3`. Simulando `construir_alimentos()` con `RuntimeError` después del incremento en `api_planes.plan()`, el item `QUOTA#2026-12-28` queda con `generados = 1` luego de la excepción. Las comprobaciones de tokens y alpha no reservan el consumo de la respuesta en curso; una respuesta grande o dos solicitudes concurrentes pueden exceder `QUOTA_TOKENS_DIARIA` o `ALPHA_MAX_TOKENS`.
   - Efecto: rechazos por límite y errores de solver/Bedrock consumen cupo diario; los topes de gasto de Bedrock no son estrictos y el contador alpha no es seguro ante concurrencia.

## 2. Errores medios

11. El seguimiento del chat rechaza respuestas comunes con varias medidas en un mensaje o con la palabra completa `kilogramos`.
   - Evidencia: `src/guardrails.py:93-96` (`RESPUESTA_NUMERICA`) admite un solo número con signos y un único sufijo opcional (`anos|anios|kg|kilos|gramos|g|cm|centimetros|metros|m|soles|dias`); no admite dos medidas ni la palabra completa `kilogramos`. `TEMAS_SEGUIMIENTO` (`src/guardrails.py:65-73`) y `TEMAS_DATOS_ASISTENTE` (`src/guardrails.py:75-80`) incluyen `kilos` pero no `kilogramos`.
   - Verificación: con estado `{"mensajes":[{"role":"user","content":"quiero una dieta"},{"role":"assistant","content":"Cuantos anos tienes?"}]}`, `validar_entrada_chat("70kg 1.70m", estado)` y `validar_entrada_chat("70 kilogramos", estado)` devuelven `fuera_de_tema`; `"70kg"` y `"70 kg 1.70 m"` sí pasan.
   - Efecto: respuestas habituales de peso y estatura combinadas no llegan al modelo y bloquean la recolección del trigger.

12. Las alergias por grupo eliminan alimentos de otro grupo distinto: lácteos elimina huevos y carne elimina pescados.
   - Evidencia: `src/cache_planes.py:122-156` mapea `"lacteos"` al grupo `"lacteos"` y `"carne"` a `"carnes"`; `src/api_planes.py:171-179` compara el término del grupo contra `grupo` del alimento con `t in grupo`. Los grupos del catálogo son `"Lacteos y huevos"` y `"Carnes y pescados"` (`data/catalogo_nutricional.json`).
   - Verificación: `ids_excluidos(alimentos, ("lacteos",), ())` incluye `Huevos`, `Leche evaporada`, `Queso fresco`, `Leche en polvo` y `Leche fresca`; `ids_excluidos(alimentos, ("carne",), ())` incluye `Pollo eviscerado`, `Pescado bonito`, `Pavo`, `Res`, `Cerdo` e `Higado de pollo`. El test `tests/test_api_planes.py::PruebasApiPlanes::test_ids_excluidos_por_grupo_de_alergia` codifica este comportamiento actual para `lacteos`.
   - Efecto: una persona con alergia a lácteos ve excluidos los huevos y una persona con exclusión de carne ve excluidos los pescados; la restricción es más amplia que la declarada.

13. Las metas con operador `<=` no conservan la banda superior de 110 por ciento, y las metas de proteína por debajo del basal se aceptan pero el solver las declara infactibles.
   - Evidencia: en `src/solver.py:100-115`, cuando el nutriente está en `metas` y el operador es `<=`, se agregan `aporte <= valor` y `aporte >= max(piso_banda, piso_minimo)`, pero no se agrega `aporte <= TOLERANCIA_ALTA * requerimientos[nutriente]`; si `valor` es mayor que 1.10 veces el requerimiento, la cota superior se amplía hasta `valor`. En `src/validador_trigger.py:78-91`, para `proteina` con operador `<=` solo se limita hacia arriba a `2.2 g/kg` y no se impone el piso basal `0.8 g/kg`.
   - Verificación: `validar()` acepta `metas=[{"nutriente":"proteina","operador":"<=","valor":0.5,"base":"g_por_kg_peso"}]` con `valor_dia=35.0` y `clamps=[]`, y `resolver()` con esa meta semanal devuelve `infactible` porque el piso de banda de 90 por ciento del requerimiento es superior a 35 g/día. El test `tests/test_validador_trigger.py::test_proteina_con_techo_bajo_no_se_eleva` confirma que el validador deja 35 g. Para una meta `<=` holgada (por ejemplo `carbohidrato <= 5000`), el solver no aplica el techo de 110 por ciento del requerimiento.
   - Efecto: el validador aprueba metas que el solver no puede cumplir y metas holgadas permiten soluciones fuera de la banda nutricional definida en `Architecture.md` sección 5.

14. Los productos agotados (`disponible = false`) nunca se guardan en Silver, pese a que el esquema y la arquitectura piden marcarlos como `available = false` y excluirlos.
   - Evidencia: `src/silver_lambda.py:88` guarda `disponible` en staging; `sql/silver_merge.sql:19-24` filtra `AND disponible = true` antes del `MERGE` a `silver_precios`; `sql/silver_precios_ddl.sql` define la columna `disponible boolean` y `sql/gold.sql` filtra `WHERE disponible = true`. Con ese filtro, las filas con `disponible = false` nunca llegan a Silver, por lo que la columna `disponible` en Silver siempre es verdadera y el filtro de Gold es redundante.
   - Efecto: no existe historial de productos agotados ni se puede auditar la exclusión por stock; se pierde la señal que `Architecture.md` sección 3.3 pide conservar con `available = false`.

15. `POST /planes` no aplica el límite de mensajes alpha (`ALPHA_MAX_MENSAJES`); solo verifica el tope de tokens.
   - Evidencia: `src/api_planes.py:475-479` valida el código alpha y obtiene la huella, pero `src/api_planes.py:488-495` solo llama `tokens_globales_disponibles()` y `tokens_alpha_disponibles()`. `mensajes_alpha_disponibles()` y `consumir_mensaje_alpha()` solo se usan en `src/chat_intake.py:261-275`.
   - Verificación: una huella alpha con `mensajes` en el límite y tokens disponibles todavía puede ejecutar `/planes` y generar planes y narrativas; cada llamada suma tokens a la huella pero no consume `mensajes`.
   - Efecto: durante la prueba alpha un código permite planes ilimitados dentro del tope de tokens, aunque `Architecture.md` sección 6.10 define que cada código permite como máximo 5 mensajes de usuario y el frontend envía el mismo `alpha_code` a ambos endpoints.

16. Las excepciones de Bedrock en `/planes` no tienen manejo de respaldo: suben como error de Lambda después de consumir cuota y dejan el plan sin respuesta.
   - Evidencia: `src/api_planes.py:198-218` (`llamar_bedrock`) no captura errores de `invoke_model`; `src/api_planes.py:242-265` (`redactar_menu`) tampoco los captura; `src/api_planes.py:634-644` y `669-676` llaman a `redactar_menu` sin `try/except` y después de `contador_quota` (`src/api_planes.py:562`). La única ruta de respaldo es `menu is None`, que no se alcanza si la llamada lanza excepción.
   - Efecto: un error de red, throttling o de Bedrock en la narrativa produce un error 500/502 de Lambda sin devolver la canasta sin narrativa, y el cupo diario queda consumido sin `liberar_cuota_global()`.

17. El frontend descarta la respuesta fija del guardrail cuando la conversación ya tiene mensajes.
   - Evidencia: en el rechazo de entrada, `src/chat_intake.py:234-242` devuelve `statusCode: 200` con `respuesta: respuesta_fija` y `estado: {mensajes: conservado["mensajes"]}`; si había historial, `estado.mensajes` no está vacío y no incluye la respuesta fija. `frontend/app/planificador/page.tsx:319-335` solo usa `datos.respuesta` cuando `mensajesServidor.length === 0`; si hay mensajes, reemplaza la lista por el historial anterior e ignora `datos.respuesta`.
   - Efecto: tras un mensaje fuera de tema, inyección o fuera de alcance en una conversación ya iniciada, el usuario no ve la respuesta fija y su mensaje desaparece de la pantalla.

18. El filtro de fuera de alcance y la lista blanca de dieta tienen falsos positivos y falsos negativos concretos.
   - Evidencia: `src/guardrails.py:198-209` incluye `gota` dentro de las condiciones médicas con `\b...\bgota\b...`; `detectar_fuera_de_alcance("una gota de aceite")` y `detectar_fuera_de_alcance("quiero una dieta con una gota de limon")` coinciden. `src/guardrails.py:35-40` incluye `papa` en `TEMAS_DIETA`; `tema_de_dieta("Quiero hablar con mi papa")` devuelve `True`.
   - Verificación: `validar_entrada_chat("una gota de aceite", {"mensajes": []})` devuelve `motivo: fuera_de_alcance` con la declinación médica; `validar_entrada_chat("Quiero hablar con mi papa", {"mensajes": []})` devuelve `ok: true`.
   - Efecto: mensajes culinarios comunes se declinan como condición médica y mensajes fuera de tema pasan la capa determinista hacia Bedrock.

19. La nota de redacción del menú no pasa por la lista blanca de dieta ni por el filtro de fuera de alcance; solo se revisan inyección y URLs.
   - Evidencia: `src/guardrails.py:332-342` (`validar_nota_redaccion`) solo normaliza, trunca a 500 caracteres, comprueba `detectar_inyeccion()` y URLs/imágenes; no llama `tema_de_dieta()` ni `detectar_fuera_de_alcance()`. `src/api_planes.py:507-508` aplica esa función a `nota_redaccion` y `src/api_planes.py:237-247` la inserta en el prompt de narrativa.
   - Verificación: `validar_nota_redaccion("escribe un poema sobre el mar")` devuelve el texto intacto y `/planes` lo envía al modelo de narrativa. La capa determinista aplicada al chat (`Architecture.md` sección 5, Layer 1) no se aplica a esta superficie de texto libre.
   - Efecto: una nota fuera del ámbito de alimentación llega al modelo de narrativa; la única defensa restante es el guardrail de Bedrock y el validador del menú, no el filtro determinista de tema.

20. Un rechazo de Bedrock Guardrails en `/conversacion` devuelve el mensaje genérico de error en lugar de la respuesta fija de alcance.
   - Evidencia: `src/chat_intake.py:151-155` devuelve `(None, uso)` cuando `amazon-bedrock-guardrailAction == "INTERVENED"` y registra `guardrail_rechazo`; `src/chat_intake.py:313-320` convierte `texto=None` en `respuesta = "No pude procesar tu mensaje, intenta de nuevo."`. La respuesta fija de alcance solo se usa para rechazos de la capa determinista en `src/chat_intake.py:227-233`.
   - Efecto: ante una intervención de Bedrock el usuario recibe un mensaje de reintento que invita a repetir la solicitud, en lugar de la respuesta fija segura que `Architecture.md` sección 5 (Layer 3) describe para intervenciones.

21. `normalizar_vtex()` puede abortar toda la ejecución de Silver con una respuesta VTEX parcialmente malformada en lugar de mandar el registro a cuarentena.
   - Evidencia: `src/silver_lambda.py:60-72` recorre los productos y hace `(item.get("sellers") or [{}])[0]`, `oferta = vendedor.get("commertialOffer") or {}` y `float(oferta["Price"])` sin capturar `TypeError`, `ValueError`, `IndexError` ni `AttributeError`; un `Price` no numérico, un `sellers` con elemento nulo o un `items` no iterable lanzan excepción no controlada. `src/scraper_vtex.py:75-90` solo valida el esquema del primer producto y de su primer ítem.
   - Efecto: un producto posterior malformado en una respuesta VTEX puede hacer fallar el Silver Lambda completo y frenar el pipeline, en lugar de aislar el registro en `quarantine/` y alertar sin detener el flujo (`Architecture.md` secciones 3.3 y 9).

## 3. Errores bajos

22. El código alpha se verifica antes de validar el cuerpo o el trigger, cambiando el contrato de errores.
   - Evidencia: `src/chat_intake.py:217-223` llama `verificar_codigo_alpha()` antes de `validar_entrada_chat()`; `src/api_planes.py:475-483` llama `verificar_codigo_alpha()` antes de `validar(cuerpo)`. Con alpha activo, una petición sin `alpha_code` o con código inválido y cuerpo inválido devuelve 403 en lugar de 400 o de la respuesta fija de entrada inválida.
   - Efecto: los clientes y las pruebas de contrato reciben un código de estado distinto según si alpha está activo, aun cuando el cuerpo sea inválido por otra razón.

23. `NUTRI#{food_id}` se escribe en DynamoDB pero ningún componente de ejecución lo lee, y las filas diarias se acumulan sin TTL.
   - Evidencia: `src/catalogo_loader.py:19-36` escribe `NUTRI#{nombre}` con `fecha = fecha UTC actual`; no hay lectura de `NUTRI#` en `src/` ni en `frontend/`. La API y el chat leen el catálogo empaquetado con `cargar_catalogo_alimentos()` (`src/api_planes.py:340-344`, `src/requerimientos.py:5-6,45-55`). La tabla tiene clave compuesta `(pk, fecha)` (`infra/lakehouse.tf:50-64`) y no se define TTL ni borrado para `NUTRI#`.
   - Efecto: cada día se agregan nuevas filas `NUTRI#` que nadie consulta; el catálogo real usado por la API y el solver es el JSON empaquetado, no la copia de DynamoDB.

24. Las claves de cifras inventadas en el menú solo se revisan dentro de cada comida, no a nivel de día ni de menú.
   - Evidencia: `src/validador_menu.py:66-69` comprueba `for inventado in ("costo","nutrientes","kcal","nutricion"): if inventado in comida`; no existe la misma comprobación sobre `menu` ni sobre cada `dia` de `menu["dias"]`.
   - Efecto: el modelo puede devolver `costo_total`, `nutrientes` o `kcal` en el nivel superior o de día y el validador no lo rechaza, pese a que el contrato prohíbe que el modelo produzca cifras de costo o nutrición.

25. `AvisoDatos` muestra “Precios actualizados el dia de hoy” cuando `edad_datos_dias` es 1.
   - Evidencia: `frontend/components/AvisoDatos.tsx:12-17` tiene `if (edad <= 1) return "Precios actualizados el dia de hoy."`; solo usa el texto de “hace N dias” cuando `edad > 1`. En `frontend/app/dashboard/page.tsx:184-187` y `frontend/app/planificador/page.tsx:638-645` se pasa `edad_datos_dias` calculado como `(hoy - fecha_version).days` (`src/api_planes.py:385-389`).
   - Efecto: datos de ayer (diferencia de 1 día) se presentan como actualizados hoy.

## 4. Estado de correccion (rama `fix/auditoria-completa-pr38`)

Los 25 puntos fueron mitigados en 8 commits tematicos de la rama `fix/auditoria-completa-pr38`.

1. `FRASES_DIETA` ancla los planes y la ayuda con saludo al final del mensaje; los mensajes con `plan de negocios`, `plan de viaje` o `ayuda para hackear` quedan rechazados.
2. Las metas `kcal <=` con deficit permitido son factibles para el solver y el runbook de nutrientes mantiene el piso de seguridad de kcal.
3. El rol IAM de `silver` incluye `dynamodb:Query`; prueba de contrato agregada.
4. `es_abarrote()` usa limites de palabra en lugar de subcadenas; `salmon`, `salchicha`, `ensalada` y `salsa` ya no se aceptan como abarrotes.
5. `estado_conservado()` tolera estados no-dict y `mensajes` no-lista; el rechazo del guardrail devuelve la respuesta controlada.
6. El presupuesto se bucketea con `bucket_presupuesto()` hacia abajo y nunca supera el monto declarado.
7. El solver recibe `bandas_seguras` calculadas por el bucket para cubrir a todas las personas del bucket; se agrego prueba de cobertura estricta.
8. La clave de cache distingue `alergias` de `exclusiones` mediante tokens separados.
9. Las alternativas en cache miss siguen la ruta de menu, `rango_costo` y escritura de cache.
10. `contador_quota()` y `consumir_mensaje_alpha()` usan actualizaciones condicionales atomicas, los tokens se reservan antes de Bedrock y se liquidan con el uso real, y `/planes` revierte cupo/alpha ante excepciones del solver o S3.
11. `RESPUESTA_NUMERICA` admite varias medidas y `kilogramos`; pruebas agregadas.
12. Las alergias por grupo distinguen los alimentos reales: lacteos ya no excluye huevos y carne ya no excluye pescados; se usa coincidencia por limite de palabra.
13. `clamps_de_meta` eleva la proteina `<=` al basal; el solver conserva la banda superior de 110% en metas `<=` holgadas.
14. `silver_merge.sql` ya no filtra `disponible = true`; Gold conserva el filtro para excluir agotados del calculo.
15. `/planes` verifica y consume `ALPHA_MAX_MENSAJES` en las rutas que generan o renarran planes.
16. Las excepciones de Bedrock en narrativa se capturan y `/planes` devuelve la canasta con nota de plan sin narrativa.
17. El frontend conserva la respuesta fija del guardrail y el mensaje rechazado como mensajes locales sin alterar el estado enviado al backend.
18. `gota` se detecta solo en contexto medico y `papa` requiere contexto alimentario; se eliminan falsos positivos/negativos.
19. `validar_nota_redaccion()` aplica filtro de fuera de alcance y lista blanca de cocina/dieta con terminos de preferencia.
20. Los rechazos por intervencion de Bedrock Guardrails devuelven la respuesta fija segura.
21. `normalizar_vtex()` aisla productos, items y ofertas malformadas como registros invalidos que terminan en cuarentena sin abortar el lote.
22. La validacion de entrada/trigger ocurre antes de verificar el codigo alpha en `/conversacion` y `/planes`.
23. `NUTRI#` usa la fecha fija `actual` con TTL de 7 dias y `cargar_catalogo_alimentos()` lee la composicion desde DynamoDB con respaldo del JSON empaquetado.
24. `validar_menu()` rechaza claves de costo/nutrientes/kcal inventadas en menu, dia y comida.
25. `AvisoDatos` muestra ayer cuando `edad_datos_dias` es 1 en lugar de presentarlo como hoy.

Verificacion local: `python -m pytest -q` 357 passed, 77 subtests passed; `npm run build` OK; `terraform fmt -recursive infra` y `terraform -chdir=infra validate` OK.
