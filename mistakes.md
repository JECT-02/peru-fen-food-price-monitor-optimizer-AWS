# Auditoría QA: discrepancias entre el plan y la implementación

Alcance: `Architecture.md` y `AGENTS.md` comparados contra el código de `src/`, la infraestructura de `infra/`, los workflows de `.github/`, el SQL de `sql/`, los datos de `data/`, el frontend de `frontend/` y los tests de `tests/`. Estado auditado: `main` en el commit `78a21c9` (incluye el PR #33). Fecha de la revisión: 2026-12-27. Este documento solo registra hallazgos; no aplica correcciones.

Método: lectura de los archivos implicados, ejecución local de `python -m pytest -q`, `python -m unittest discover tests -q`, `terraform -chdir=infra fmt -check -recursive`, `terraform -chdir=infra validate`, `npm run build` en `frontend/`, sondeos con Python sobre reglas deterministas y validación de Terraform en un worktree limpio sin `dist/`. Las rutas de AWS no se ejecutaron en vivo; lo que depende de credenciales o de servicios desplegados se marca como pendiente de verificación.

Resultado local de la suite en `main`: `280 passed`, `19 subtests passed`. Con los `dist/*.zip` locales presentes, `terraform validate` pasa; en un worktree limpio sin `dist/`, falla. El build estático del frontend pasa. No hay archivo de estado de Terraform ni evidencia de despliegue aplicado en AWS.

## 1. Bloqueantes

1. `/planes` falla al leer el recetario desde S3 en AWS porque `recetario_ambiente()` devuelve el objeto JSON completo, no la lista de recetas.
   - Evidencia: `src/api_planes.py:48-54` devuelve `json.loads(cuerpo)` cuando `RECETARIO_BUCKET` está definido. `data/recetario.json` tiene la forma `{"recetas": [...]}` y `src/retrieval.py:7-8` (`cargar_recetario`) extrae `["recetas"]` en la ruta local. En AWS `RECETARIO_BUCKET` siempre está definido (`infra/producto.tf:18`) y el objeto subido es `data/recetario.json` (`infra/recetario.tf`).
   - Efecto: `src/api_planes.py:537-538` y `560-562` pasan el diccionario a `filtrar_por_ingredientes()`, que itera recetas y ejecuta `receta["ingredientes"]` (`src/retrieval.py:15-18`); al iterar el diccionario obtiene la cadena `"recetas"` y lanza `TypeError: string indices must be integers`. Ocurre después del solver, en todo plan factible y en toda renarración. Los tests parchean `recetario_ambiente` (`tests/test_api_planes.py:343, 388, 418, 456`), por lo que no detectan el fallo.

2. `silver_lambda.registrar_presentacion()` consulta DynamoDB sin la clave de rango obligatoria `fecha`.
   - Evidencia: la tabla tiene `hash_key = "pk"` y `range_key = "fecha"` (`infra/lakehouse.tf:50-64`). `src/silver_lambda.py:435` ejecuta `tabla.get_item(Key={"pk": pk})` y no incluye `fecha`. La función se invoca siempre que hay válidos VTEX (`src/silver_lambda.py:355-356`).
   - Efecto: DynamoDB real responde `ValidationException` por clave incompleta; el pipeline Silver falla antes de escribir el Parquet válido en staging. Los tests usan una tabla falsa que no valida la clave (`tests/test_silver_lambda.py:168-170` y similares).

3. El job de CI `validacion-terraform` falla en un checkout limpio porque `dist/*.zip` está ignorado y Terraform evalúa `filebase64sha256()` sobre archivos ausentes.
   - Evidencia: `.gitignore:7` ignora `dist/`; los recursos Lambda usan `source_code_hash = filebase64sha256("${path.module}/../dist/<nombre>.zip")` en `infra/lambdas.tf`, `infra/lakehouse.tf`, `infra/producto.tf` y `infra/catalogo_loader.tf`. `.github/workflows/ci.yml:31-41` ejecuta `terraform init -backend=false` y `terraform validate` sin construir antes los ZIP.
   - Verificación: en un worktree temporal limpio sin `dist/`, `terraform validate` terminó con error en los siete `filebase64sha256` (`catalogo_loader.zip`, `silver.zip`, `dynamodb_loader.zip`, `scraper_vtex.zip`, `scraper_sisap.zip`, `planes.zip`, `chat.zip`). En local pasa solo porque existe `dist/` ignorado. El workflow de despliegue sí construye los ZIP antes del `plan`, pero el CI de push y PR no.

4. Los `MERGE` de Silver filtran particiones sin ceros a la izquierda y dejan de leer staging en meses de enero a septiembre y días 1 a 9.
   - Evidencia: Silver escribe las particiones con mes, día y hora formateados a dos dígitos (`src/silver_lambda.py:309-313`: `month={:02d}`, `day={:02d}`, `hour={:02d}`). `sql/silver_merge.sql:20-22` y `sql/silver_merge_mayorista.sql:12-14` comparan las columnas de partición con `CAST(month(current_date) AS string)` y `CAST(day(current_date) AS string)`, que producen `"1"`, `"2"`, ..., `"9"` sin cero inicial.
   - Efecto: con particiones Hive normales, `month = "01"` no coincide con `"1"` y `day = "05"` no coincide con `"5"`; el `USING` queda vacío, Silver no recibe filas y Gold/DynamoDB no se actualizan. Hoy los tests solo verifican presencia de cadenas en el SQL (`tests/test_lakehouse_sql.py:53-58`) y la fecha de prueba es diciembre, por lo que no se detecta.

5. Gold descarta todos los precios por litro, por lo que los alimentos que solo se venden por litro nunca llegan al dashboard ni al optimizador.
   - Evidencia: Silver normaliza y guarda `precio_por_l` (`src/presentaciones.py:76-85`, `src/silver_lambda.py:55-56`, `sql/silver_precios_ddl.sql:9`), pero la CTE `base` de `sql/gold.sql:3-15` filtra `precio_por_kg IS NOT NULL` y calcula `min/max/median` solo sobre `precio_por_kg`. El optimizador lee `PRICE#{nombre}` desde DynamoDB (`src/api_planes.py:82-99`) y excluye el alimento con `"sin precio en DynamoDB"` si no existe.
   - Efecto: productos como leche fresca o aceite vegetal vendidos en presentación de 1 L quedan sin `PRICE#`, sin historia y sin canasta. `Architecture.md` 3.3/3.4 pide precio por kg o L y excluir los litros solo de la brecha mayorista-minorista, no de las métricas diarias.

6. La brecha mayorista-minorista de Gold une fechas de calendarios distintos y queda nula o desalineada.
   - Evidencia: Silver asigna `fecha_ingesta` con la hora UTC actual de ejecución (`src/silver_lambda.py:35, 52`; `sql/silver_merge.sql:7`), y Gold usa `date(fecha_ingesta)` como fecha minorista (`sql/gold.sql:6`). El mayorista usa `fecha_dato`, la fecha de negocio que SISAP consultó (`src/silver_lambda.py:215-220, 236`; `src/scraper_sisap.py:54-59`). El join es `m.fecha_dato = g.fecha` (`sql/gold.sql:63-65`).
   - Efecto: a las 02:00 UTC (21:00 Lima del día anterior) SISAP consulta el día Lima actual, que es el día UTC anterior al de la partición minorista; a las 10:00 UTC (05:00 Lima) SISAP consulta el día Lima anterior, que tampoco coincide con la fecha UTC minorista. La brecha queda nula en las corridas normales pese a que el pipeline calcula y publica la columna.

7. Las alergias declaradas por grupo no excluyen alimentos; solo se buscan como subcadena del nombre.
   - Evidencia: `src/api_planes.py:128-140`: las alergias se comparan solo contra `nombre` (`if any(t in nombre for t in alergias_texto)`), mientras las exclusiones se comparan contra `nombre` o `grupo`. `AGENTS.md` y `Architecture.md` 5 exigen aplicar alergias y exclusiones por alimento o grupo como restricciones duras. `src/cache_planes.py:26-93` agrupa términos como `lacteos`, `gluten`, `frutos_secos`, pero esas agrupaciones no se usan al construir los IDs excluidos.
   - Verificación: con alimentos de `Lacteos y huevos` y de `Cereales y derivados`, `ids_excluidos(..., alergias=("lacteos",))` y `ids_excluidos(..., alergias=("gluten",))` devuelven `()`. Es un riesgo de seguridad alimentaria para el usuario.

## 2. Altos

8. El historial del cliente no se marca como dato no confiable ni se delimita al enviarlo al modelo.
   - Evidencia: `src/chat_intake.py:190-214` arma `conversacion_modelo = historial + [{"role": "user", "content": bloque_usuario + contexto}]`. Solo el mensaje actual va dentro de `<mensaje_usuario>` y `contexto_plan` dentro de `<contexto_plan>`; los turnos previos de `estado.mensajes` se envían como mensajes normales `user`/`assistant`. El prompt (`src/chat_intake.py:22-58`) solo declara como dato el texto entre etiquetas del mensaje actual y `contexto_plan`, no el historial.
   - Efecto: contradice `Architecture.md` 5/6 y `AGENTS.md` ("client-supplied history marked as untrusted data and delimited"). Un cliente manipulado puede forjar turnos `assistant` o meter texto de instrucciones en turnos previos que pasen el filtro de inyección y lleguen al modelo como historial privilegiado. El validador de trigger sigue siendo la frontera para ejecutar el solver, pero el endurecimiento del prompt queda incompleto.

9. La lista blanca de tema dieta (`TEMAS_DIETA`) produce falsos positivos con mensajes benignos y falsos negativos con temas fuera de alcance.
   - Evidencia: `src/guardrails.py:30-45` define la lista con coincidencia exacta de palabra (`re.search` con límites en `src/guardrails.py:90-96`). No contiene `alimentacion` ni `alimentación`; sí contiene palabras genéricas como `plan`, `dia`, `edad`, `precio`, `hola`, `buenas`. `validar_entrada_chat()` exige que el mensaje o el historial contengan un término (`src/guardrails.py:214-218`).
   - Verificación: `tema_de_dieta("Quiero mejorar mi alimentacion")` devuelve `False`; `tema_de_dieta("Como hago un plan de negocios")` devuelve `True`; `tema_de_dieta("Hola, necesito ayuda con mi alimentación")` solo pasa por `hola`, no por alimentación. Contradice `Architecture.md` 9 y `AGENTS.md` Testing Requirements ("diet-benign messages pass and the measured false-positive rate is reported").

10. El tamizaje determinista de condiciones médicas está incompleto y el formulario del planificador no recoge embarazo, lactancia ni condiciones médicas.
    - Evidencia: `PATRONES_FUERA_DE_ALCANCE` en `src/guardrails.py:102-116` solo enumera un subconjunto de condiciones (diabetes, hipertensión, celiaquía, renal, cáncer, tiroides, trastornos alimentarios, cirugía bariátrica, infarto, embolia, etc.). `detectar_fuera_de_alcance("Tengo anemia")` devuelve `[]`, mientras `anemia` está en `TEMAS_DIETA` (`src/guardrails.py:37`) y el mensaje pasa el filtro. `src/validador_trigger.py:49-55` solo declina si la persona trae `embarazo`, `lactancia` o `condiciones_medicas`; el formulario avanzado `frontend/components/MosaicoObjetivos.tsx` construye la persona solo con edad, sexo, peso, estatura y actividad, sin esos campos.
    - Efecto: un usuario con una condición médica que use el formulario recibe plan sin declinación determinista; un mensaje de chat con condiciones no enumeradas puede llegar al modelo. `Architecture.md` 1/6 y `AGENTS.md` establecen embarazo, lactancia y condiciones médicas fuera de alcance y declinación determinista antes del modelo.

11. Silver manda los outliers robustos a cuarentena, eliminando del pipeline los saltos reales de precio que el producto debe monitorear; además contradice el hallazgo EDA documentado.
    - Evidencia: `src/silver_lambda.py:88-118, 153-166, 169-212` marca atípicos con IQR y los concatena a `cuarentena`; el `handler` solo escribe en staging los `validos` (`src/silver_lambda.py:347-367`). `sql/silver_merge.sql` solo lee staging. `Architecture.md` 5 dice "If a price rises sharply, it is flagged for an alert on the dashboard", `Architecture.md` 3.3 manda outliers a cuarentena, y `docs/hallazgos_eda.md` (secciones 4 y 5) concluye explícitamente "Outliers: no se descartan, son la señal" y recomienda un umbral de alerta de salto cercano al 30% (p99), no descarte. No hay una regla implementada de alerta por salto fuerte distinta de la cuarentena.
    - Efecto: una subida real de precio de un producto queda fuera de Silver, Gold, DynamoDB y del dashboard, que es el evento que el sistema afirma monitorear. No hay ADR que resuelva la contradicción entre `Architecture.md`, el EDA y la implementación.

12. El validador de menú no valida el horizonte de días ni el tope acumulado de gramos por alimento.
    - Evidencia: `src/validador_menu.py:37` recibe `(menu, canasta, recetas_usadas)` y no recibe `dias`. Solo exige que cada día tenga comidas (`src/validador_menu.py:47-50`) y que la suma total de ingredientes cubra el piso de la canasta (`src/validador_menu.py:103-110`); el límite superior de gramos se comprueba por comida individual (`src/validador_menu.py:74-80`), no sobre el total acumulado por alimento. Verificación: un menú de un solo día con todos los gramos semanales de la canasta es aceptado por `validar_menu()`.
    - Efecto: el modelo puede devolver un menú de 1 día para un plan semanal o concentrar el consumo, y el validador lo aprueba si cuadran costo y nutrientes. `Architecture.md` 6.4/6.5 y `AGENTS.md` definen la narrativa como comidas por día y el validador debe rechazar desviaciones contra el solver.

13. La normalización de presentaciones multiplica mal los paquetes que expresan unidades con `x N un` sin la palabra `pack` o `paquete`.
    - Evidencia: `src/presentaciones.py:57-65` detecta `6 un` como `numero=6`; `src/presentaciones.py:103-105` entra en la rama `peso is not None and numero is not None` y hace `numero = numero if paquete else None`, descartando el número cuando `extraer_paquete()` no encontró `pack`/`paquete`. La multiplicación solo ocurre si `paquete is not None` (`src/presentaciones.py:118-120`).
    - Verificación: `clasificar("Aceite vegetal 1 L x 6 unidades", "")` devuelve `peso=1.0, unidad="L", numero_unidades=None, paquete=None`; `clasificar("Aceite vegetal 1 L x 6 un", "")` devuelve lo mismo. El precio del paquete de 6 L se divide entre 1 L, sobreestimando el precio por litro seis veces. Contradice `Architecture.md` 3.3 y `AGENTS.md`: reglas explícitas para `pack`/`unit` sin asumir peso.

14. `scraper_vtex.esquema_inesperado()` no detecta respuestas JSON que no sean listas.
    - Evidencia: `src/scraper_vtex.py:75-88`: si `respuesta.json()` devuelve un diccionario (por ejemplo un error de la tienda con HTTP 200), `if not isinstance(datos, list) or not datos: return False`. Luego `sin_resultados()` también devuelve `False` para un diccionario (`src/scraper_vtex.py:67-72`). El scraper solo suma `escritos` y no marca `descartados` ni publica alerta por esquema (solo alerta si hay fallos/descartados/interrumpidos, `src/scraper_vtex.py:168-170`).
    - Efecto: un cambio de esquema que devuelva un objeto JSON pasa como respuesta escrita; Silver posteriormente registra `vtex_cuerpo_invalido` y la omite sin alerta SNS. Contradice `Architecture.md` 9 y `AGENTS.md`: alerta cuando la fuente devuelve 0 filas o cambia el esquema.

15. El scraper VTEX puede superar el tiempo de Lambda antes de completar las 216 consultas.
    - Evidencia: `src/scraper_vtex.py:113-115` genera una consulta por cada uno de los 72 términos de `src/catalogo.py` y cada tienda configurada; `infra/terraform.dev.tfvars` y `terraform.prod.tfvars` configuran tres tiendas (`plazavea, wong, metro`), es decir 216 consultas secuenciales. Entre cada consulta, incluso en `continue` o error, el bloque `finally` duerme un jitter de 2 a 5 segundos (`src/scraper_vtex.py:162-165`). La Lambda tiene timeout de 900 s (`infra/lambdas.tf:11`). Solo el jitter en el peor caso suma 216 × 5 = 1080 s, y en promedio 756 s antes de contar latencia de red y reintentos. `hay_tiempo()` corta cuando quedan 15 s (`src/scraper_vtex.py:91-99, 123-127`), dejando consultas pendientes y marcando `vtex_interrumpido`.
    - Efecto: es probable que las corridas se interrumpan de forma sistemática y no alcancen la tasa de éxito de 90% que exige F0 para las dos corridas diarias. `INGESTA_LOTE = 50` solo agrupa el bucle; no reduce el número de peticiones ni el jitter.

16. La clave de caché incluye el peso exacto a través del techo de proteína, rompiendo el bucketing declarado.
    - Evidencia: `src/api_planes.py:434-436` pasa `peso_kg=revision["persona"]["peso_kg"]` a `derivar_pisos_y_techos()`; esa función calcula `techos["proteina"] = peso_kg * proteina_meta_g_por_kg_max * dias` (`src/api_planes.py:70-72`). `src/api_planes.py:446-451` pasa `techos=pisos/techos` a `clave_plan`, y `src/cache_planes.py:125-130` los incluye redondeados a 2 decimales, no en buckets. El resto de parámetros sí se bucketea (`src/cache_planes.py:108-117`).
    - Efecto: dos personas con requerimientos en el mismo bucket pero pesos distintos generan claves de caché distintas y no comparten plan; además el techo derivado del peso exacto actúa como huella en el hash, contra `Architecture.md` 6.9 y `AGENTS.md` ("bucketed parameters narrower than the nutritional tolerance"). No hay test que cubra dos personas con el mismo bucket y peso distinto a través de `plan()`.

17. Las alternativas MGA de objetivos distintos de `min_costo` se etiquetan con objetivo `min_costo`, y al elegirlas el plan cambia de objetivo.
    - Evidencia: `src/solver.py:304` llama `extraer_solucion(x, alimentos, "min_costo", ...)` de forma fija dentro de `resolver_mga()`, sin recibir el objetivo original. En `src/api_planes.py:577-586`, `renarrar_alternativa()` actualiza `plan_cacheado["objetivo"] = elegida.get("objetivo")`. Si el plan base era `max_proteina`, `max_hierro`, `min_carbohidrato` u otro, las alternativas llevan `"objetivo": "min_costo"`; al pedir `narrar_alternativa` el plan superior pasa a mostrar "Ahorrar (minimo costo)" en `frontend/app/planificador/page.tsx` (`OBJETIVOS_ETIQUETA[plan.objetivo]`).
    - Efecto: inconsistencia funcional visible en la pestaña de alternativas y en el encabezado del plan tras elegir una alternativa. Los tests MGA no cubren objetivos distintos de `min_costo` en la API.

18. La edad de datos del plan se calcula con la fecha máxima entre todos los alimentos, ocultando alimentos individualmente viejos.
    - Evidencia: `src/api_planes.py:95-96, 116-118` acumula la fecha de cada `PRICE#` con precio (antes de validar composición/precio) y devuelve `edad` basada en `max(fechas)`. `src/api_planes.py:512-518` publica ese único `edad_datos` y `aviso_datos` para toda la canasta; no expone la fecha por alimento en la respuesta del plan. El frontend muestra `AvisoDatos` con ese valor global (`frontend/app/planificador/page.tsx`).
    - Efecto: si un alimento usa un precio de hace meses y otro se actualizó hoy, el plan avisa "precios de hoy" y el usuario no ve la antigüedad del alimento viejo, contra `Architecture.md` 5 ("stale data uses the last price and exposes its age"). `GET /precios` sí devuelve `fecha` por alimento, pero la tabla del dashboard no la muestra y `AvisoDatos` usa `edad_datos_dias` global y frescura por fuente, no por alimento.

19. El filtro de categorías de la canasta está definido pero no se aplica en el scraper VTEX.
    - Evidencia: `src/catalogo.py:109-161` define `PRODUCTO_CLASE` y `CLASE_CATEGORIAS` (restricción por categorías para evitar falsos positivos), pero `src/scraper_vtex.py:12` solo importa `TERMINOS` y `procesar()` consulta el endpoint público únicamente con el término de búsqueda (`src/scraper_vtex.py:113-132`), sin usar `PRODUCTO_CLASE` ni `CLASE_CATEGORIAS` ni un parámetro de categoría. `docs/bitacora.md` ya registró matches falsos históricos por falta de filtro (zapatera para "ajo", frascos para "azúcar", panetón para "pan").
    - Efecto: contradice `Architecture.md` 3.1 y `AGENTS.md` Data Rules ("restricted basket categories") y permite que productos fuera de la canasta resuelvan por alias/fuzzy y entren a Silver como válidos.

20. `META#version` recibe TTL de 48 horas aunque el contrato lo describe sin TTL, y `api_planes` cae a la fecha actual cuando desaparece.
    - Evidencia: `src/silver_lambda.py:404-409` guarda `META#version` con `expires_at = now + 48*3600`. `Architecture.md` 3.5 y `AGENTS.md` DynamoDB Keys documentan TTL de 48 h solo para `META#freshness#{fuente}` y describen `META#version` como el timestamp UTC de la última corrida Silver con filas válidas, sin TTL. `src/api_planes.py:441-445` usa `version_ingesta` o `fecha_hoy` si no existe.
    - Efecto: tras 48 h sin corridas válidas, el `version_precios` del plan cambia al día actual y se generan claves de caché nuevas aunque los precios sean los mismos; además el timestamp se actualiza por cada fuente válida dentro de la misma corrida (`src/silver_lambda.py:399-409` se llama por fuente desde `handler`), no una sola vez al cerrar la corrida.

21. Los `MERGE` de Silver dependen de una marca de tiempo de ejecución y de un SKU que puede ser nulo, por lo que no son idempotentes ante reintentos.
    - Evidencia: `src/silver_lambda.py:35, 52` asigna `fecha_ingesta = datetime.now(timezone.utc).isoformat()` al normalizar cada objeto Bronze; `sql/silver_merge.sql:25-28` usa `t.fecha_ingesta = s.fecha_ingesta AND t.sku = s.sku` como clave del `MERGE`. Reprocesar el mismo Bronze en otro intento genera una `fecha_ingesta` distinta y filas nuevas; si `sku` es nulo (`src/silver_lambda.py:60` usa `item.get("referenceCode")`), `NULL = NULL` no empata y también inserta filas nuevas.
    - Efecto: reintentos de Step Functions o reprocesos manuales duplican filas en `silver_precios` y alteran medias/medianas diarias (aunque los extremos no cambien). `sql/silver_merge.sql` no tiene una clave natural de negocio estable independiente de la hora de Silver.

## 3. Medios y menores

22. Gold escanea las tablas Iceberg completas en cada corrida, sin filtro de partición.
    - Evidencia: `sql/gold.sql:1-66` lee `silver_precios` y `silver_mayorista` completas y fusiona todo el histórico en cada ejecución; `infra/stepfunctions.asl.json:363-385` ejecuta `ConstruirGold` dos veces al día. `Architecture.md` 8 y `AGENTS.md` Cost Controls exigen mantener las consultas Athena filtradas por partición y dentro del límite de escaneo de 100 MB (`infra/lakehouse.tf:10`). Con 28 alimentos, dos corridas diarias y 365 días de historia más el crecimiento mayorista, el escaneo deja de estar acotado por fecha y puede acercarse al corte del workgroup.

23. El empaquetado no fija plataforma para los scrapers y contradice la regla de pinear arquitectura en cada build.
    - Evidencia: `scripts/build_zips.py:19-24` declara `"plataforma": None` para `scraper_vtex` y `scraper_sisap` aunque instalan `httpx==0.29.0`; las Lambda usan `architectures = [var.lambda_architecture]` con `arm64` (`infra/lambdas.tf:9`, tfvars). `Architecture.md` 2 y `AGENTS.md` Fixed Technical Decisions exigen fijar arquitectura en cada Lambda y build de dependencias. `httpx` y sus dependencias parecen puras, pero el build no está pineado y puede arrastrar binarios del host en futuras dependencias. `dynamodb_loader` y `catalogo_loader` no tienen dependencias externas.

24. Permisos IAM más amplios que el privilegio mínimo declarado.
    - Evidencia: el rol de Step Functions concede todas las acciones de Athena sobre `Resource = ["*"]` (`infra/lakehouse.tf:136-145`); el rol `planes` conserva `dynamodb:Scan` (`infra/producto.tf:134`) aunque `listar_precios()` ya consulta con `Query`; los roles `scrapers` y `silver` permiten logs sobre `/aws/lambda/${project}-${environment}-*` en lugar del log group propio (`infra/iam.tf`). `Architecture.md` 8 fija IAM de menor privilegio por función.

25. El formulario avanzado del planificador pierde metas múltiples cuando edita un trigger que ya viene del chat.
    - Evidencia: `frontend/components/MosaicoObjetivos.tsx` `camposDesdeTrigger()` toma `trigger.metas?.[0]` y arma los campos con una sola meta; `validarCampos()` también construye como máximo una meta. El contrato del trigger acepta una lista `metas` (`src/validador_trigger.py:107-159`), y el servidor rechaza metas duplicadas por nutriente pero admite varios nutrientes distintos. Si el chat produce dos metas y el usuario pulsa "Ajustar datos", la edición descarta la segunda al reenviar.

26. La caché usa la fecha UTC como parte de la clave de tabla, por lo que una entrada de menos de 24 h es inaccesible tras la medianoche UTC.
    - Evidencia: `src/api_planes.py:403, 452-453` consulta `Key={"pk": f"CACHE#{clave}", "fecha": fecha_hoy}` con `fecha_hoy = hoy_utc().isoformat()`; `src/cache_planes.py:136-143` crea `item_cache` con `fecha` igual a la fecha UTC actual y `expires_at = ahora + 24 h`. `Architecture.md` 6.9 y `AGENTS.md` fijan TTL de 24 h; el rango `fecha` de la tabla obliga a que la entrada anterior no se encuentre al cambiar el día UTC aunque su `expires_at` siga vigente.
    - Efecto: la tasa de acierto de caché cae a cero alrededor de la medianoche UTC para planes generados el día anterior; no hay un test de lectura de caché cruzando el cambio de fecha.

27. La UI no permite declarar embarazo, lactancia ni condiciones médicas ni alergias por grupo en el formulario; además el chat depende del modelo para pedir esos campos.
    - Evidencia: `frontend/components/MosaicoObjetivos.tsx` solo expone edad, sexo, peso, estatura, actividad, objetivo, meta, presupuesto, alergias y exclusiones; `PersonaTrigger` en `frontend/components/Chat.tsx` sí declara opcionales `embarazo`, `lactancia` y `condiciones_medicas`, pero el formulario no los muestra. En el chat, `src/chat_intake.py:36-50` pide al modelo declinar y llenar esos campos, pero la garantía es del prompt y del validador de trigger; si el modelo no emite los campos, `revisar_alcance()` no tiene con qué declinar (`src/validador_trigger.py:49-55`).

28. `detectar_fuera_de_alcance` se aplica solo al mensaje actual del chat, no al historial ni al formulario, y `validar_entrada_chat` no revisa el estado por condiciones médicas.
    - Evidencia: `src/chat_intake.py:170-191` valida el estado solo por inyección (`src/guardrails.py:200-212`); `src/guardrails.py:189-191` llama `detectar_fuera_de_alcance()` únicamente sobre `mensaje_normalizado`, no sobre `historial`. En el formulario no existen esos campos (ver punto 10). Esto deja abierta la vía de un estado manipulado o de un plan generado por formulario para una persona con condición médica.

29. El `validador_trigger` acepta booleanos y trunca decimales en la edad antes de normalizar.
    - Evidencia: `src/validador_trigger.py:29-46` convierte `float(persona[campo])`; en Python `float(True) == 1.0`, así que `edad`, peso o estatura booleanos pasan rangos. Luego `src/validador_trigger.py:181-187` hace `int(persona["edad"])`, truncando por ejemplo `1.9` a `1` después de que el rango aceptó el valor original. Es un caso de borde de validación de esquema, no cubierto por los tests.

30. `data/catalogo_nutricional.json` contiene 4 filas macro de referencia dentro de `requerimientos` y `docs`/`Architecture.md` hablan de 22 grupos de micronutrientes; no rompe el cálculo pero confunde el contrato de datos.
    - Evidencia: `src/requerimientos.py:49-55` carga todas las filas de `requerimientos` en un diccionario `(grupo, nutriente) -> cantidad`; el JSON tiene 92 filas: 88 de micronutrientes (22 grupos × 4) más 4 filas de `kcal`, `proteina`, `grasa` y `carbohidrato` para `adulto_mujer_30_49`. `requerimientos_persona()` solo consulta `MICRONUTRIENTES` (`src/requerimientos.py:42, 112-113`), por lo que las 4 filas extra no se usan; `docs/bitacora.md` y `tasks_conversacional.md` describen 88 filas/22 grupos sin mencionar las 4 extra.

31. `docs/hallazgos_eda.md` fija decisiones de outliers, alertas y consolidación de entidades que no coinciden con `Architecture.md`, `AGENTS.md` y el código actual.
    - Evidencia: `docs/hallazgos_eda.md` secciones 4-5 dice no descartar outliers estadísticos (solo marcarlos) y usar alerta de salto ~30%, mientras `Architecture.md` 3.3 y `src/silver_lambda.py` los mandan a cuarentena y no existe una alerta de salto en Silver/Gold. También recomienda consolidar `Papa Blanca`/`Papa Yungay`; el mapeo mayorista solo tiene `Papa Blanca` y `entidades.EXCLUIDOS` contiene `papa yungay`. `docs/plan_frontend_evolucion.md:36` y `tasks_conversacional.md` hablan de TTL de `HIST#` de 90 días, mientras `Architecture.md` 3.5, `AGENTS.md` y `src/dynamodb_loader.py:5` usan 365 días.

32. Inconsistencia de licencia nutricional entre `Architecture.md` y `docs/fuentes_legal.md`.
    - Evidencia: `Architecture.md:101` afirma "License verified from the document itself: total or partial reproduction is authorized with source citation"; `AGENTS.md:138` dice "license verified in F0"; `docs/fuentes_legal.md:31-33` dice que no se encontró licencia abierta explícita y que la confirmación formal de términos de uso y redistribución con el INS sigue siendo ítem abierto. No hay registro de cierre del ítem en el repositorio.

33. `Architecture.md` mantiene Vivanda como cadena VTEX en alcance mientras la decisión legal y la configuración la excluyen.
    - Evidencia: `Architecture.md:46` enumera "Plaza Vea, Metro, Wong, Vivanda"; `docs/fuentes_legal.md` concluye que `vivanda.myvtex.com` declara `Disallow: /` y que queda excluida; `infra/terraform.dev.tfvars`, `infra/terraform.prod.tfvars` y `src/catalogo.py:3` usan solo `plazavea, wong, metro`. La exclusión está implementada, pero el documento fuente de verdad sigue listando la tienda.

34. `AGENTS.md` y `Architecture.md` difieren en el alcance del piso de carbohidratos.
    - Evidencia: `AGENTS.md:94` dice "carbohydrate at 130 g/day minimum for adults"; `Architecture.md:106` dice "carbohydrate minimum 130 g/day (IOM reference, applied to every age)"; `src/requerimientos.py:100-103` aplica el piso de 130 g/día a cualquier edad. El código sigue a `Architecture.md`; el texto de `AGENTS.md` queda desactualizado.

35. Hay documentación de tareas/bitácora que referencia archivos, conteos y flujos que ya no existen en `main`.
    - Evidencia: `tasks_fase2.md` describe 2 Lambdas, 4 schedules y 12 parámetros SSM; el despliegue actual declara 7 Lambdas, 2 schedules y 19 parámetros (`docs/despliegue_f0.md`, `infra/`). `tasks_fase3.md` cita `src/optimizador_lambda.py` y `scripts/prueba_solver_real.py`, que no están en el repositorio; `tasks_conversacional.md` cita `src/ingesta.py`, `src/sisap.py` y `sql/gold_limpieza.sql`, eliminados o no presentes. `docs/decisiones_transform.md` describe tablas SQL Server (`consulta_bronze`, `producto_precio_neto`) ajenas al lakehouse actual. Es deriva documental que puede inducir a error en la ventana F0.

36. El contrato de `META#version` se actualiza por fuente y no por corrida, y el cache lee el timestamp completo de la última fuente procesada.
    - Evidencia: `src/silver_lambda.py:355-360` llama `registrar_freshness()` dentro del bucle de llaves Bronze por fuente; cada llamada sobrescribe `META#version` en `src/silver_lambda.py:404-409`. En una corrida con VTEX y SISAP, el valor final corresponde a la última fuente con válidos, no a un cierre atómico de corrida. No se registra una versión de corrida ni se comprueba que todas las fuentes hayan terminado antes de publicar el plan. Impacto bajo mientras las corridas sean cortas y secuenciales, pero la semántica "last Silver run with valid rows" de `Architecture.md` 3.5 no se cumple estrictamente.

## 4. Cobertura de pruebas que oculta hallazgos

- `tests/test_api_planes.py:343, 388, 418, 456` parchean `recetario_ambiente`, por lo que el fallo de lectura del diccionario S3 (punto 1) no se ejecuta en tests.
- `tests/test_silver_lambda.py` y `tests/test_api_planes.py` usan tablas DynamoDB falsas que aceptan `get_item` con cualquier clave; no detectan la ausencia de `fecha` (punto 2).
- `tests/test_lakehouse_sql.py` solo verifica cadenas (`assertIn`) en el SQL, no ejecuta Athena ni valida formato de particiones, precios por litro ni join de fechas; los puntos 4, 5, 6 y 22 no tienen cobertura.
- No hay test de `terraform validate` sobre un checkout sin `dist/`; el propio CI fallaría en el primer PR (punto 3).
- `tests/test_producto.py` valida menús de un día sin conocer el horizonte solicitado; no cubre el punto 12.
- No hay test de alergias por grupo (`lacteos`, `gluten`) que verifique el solver; `tests/test_api_planes.py` cubre bucket de alergias en la clave, no la exclusión de alimentos (punto 7).
- `tests/test_guardrails.py` cubre mensajes benignos concretos, pero no el caso `alimentacion` sin la palabra `hola`/`menu` ni mensajes fuera de tema con palabras genéricas (`plan`) (punto 9).
- No hay tests de `presentaciones` con packs `1 L x 6 unidades` sin la palabra `pack` (punto 13).
- No hay tests de `MGA` con objetivos distintos de `min_costo` (punto 17) ni de la clave de caché con pesos distintos dentro del mismo bucket (punto 16).
- No hay test de integración local del flujo S3 `RECETARIO_BUCKET` con la forma real de `data/recetario.json` ni de `silver_lambda.registrar_presentacion` con una tabla de clave compuesta.

## 5. Verificado sin problema en local

- `python -m pytest -q`: `280 passed`, `19 subtests passed`, con warnings de deprecación de PuLP por construcción directa de variables.
- `python -m unittest discover tests -q`: `Ran 280 tests ... OK`.
- `terraform -chdir=infra fmt -check -recursive`: sin diferencias.
- `terraform -chdir=infra validate`: válido con los `dist/*.zip` locales presentes; no válido en worktree limpio sin `dist/` (punto 3).
- `npm run build` en `frontend/`: compilación y exportación estática correctas; rutas `/`, `/dashboard` y `/planificador` generadas.
- Datos: `data/catalogo_nutricional.json` contiene 72 alimentos, 24 con desperdicio mayor a 0, 22 grupos de requerimiento (92 filas, 88 de micronutrientes y 4 macro de referencia), 264 filas de `energia_por_edad` y 116 recetas; los nombres de recetas y de las 8 ranuras existen en el catálogo y ninguna ranura incluye alimentos con composición incompleta.
- `src/catalogo.py` tiene 72 términos que coinciden exactamente con los 72 nombres del catálogo; `NOMBRES_TIENDAS` excluye Vivanda.
- El frontend muestra sustitutos baratos en el dashboard (`frontend/app/dashboard/page.tsx`), la tabla de precios ordena por magnitud de cambio y la confirmación muestra la banda kcal 90-110%.
- La prueba backend de extremo a extremo (`tests/test_e2e_flujo.py`) y las pruebas de guardrails, solver, MGA, menú, trigger, scrapers, lakehouse y contrato de infraestructura están incluidas en la suite y pasan.

## 6. Pendientes de verificación externa (no confirmados en local)

- Despliegue real en AWS: no hay state de Terraform en `infra/` ni evidencia de un `apply`; el runbook `docs/despliegue_f0.md` mantiene pasos manuales y aprobaciones. Queda por confirmar en la ventana F0 el `terraform plan/apply` con el bucket de estado S3, la creación/lectura de tablas Iceberg y `MSCK REPAIR` en Athena, la ejecución síncrona de Athena desde Step Functions, los permisos IAM efectivos y la integración de Amplify.
- Bedrock: acceso a `deepseek.v3.2`, formato real de respuesta de `InvokeModel`, precios, cuota y cobertura en español de Bedrock Guardrails; el guardrail y su versión están definidos en `infra/guardrail.tf`, pero no se han ejecutado contra AWS.
- Fuente VTEX: el campo real de disponibilidad (`Available` vs. la variante `Availablity` usada como fallback en `src/silver_lambda.py:67-73`), el comportamiento real de búsqueda por los 72 términos y la tasa de respuesta/bloqueos en la corrida de 7 días.
- Fuente SISAP: respuesta real del endpoint y parser sobre el HTML vigente; el formato de 36 códigos y el mapeo mayorista de 29 filas está sin ejecución en vivo.
- Brecha mayorista-minorista: la fórmula con factores `1.0` y su alineación de fechas requieren decisión y prueba en vivo; los factores están documentados como `1.0` provisionales.
- Nutrición: revisión del nutricionista de fórmulas, factores de actividad, topes pediátricos, porción por etapa, rendimiento de cocción y licencia de redistribución CENAN/INS.
- Frontend/Amplify: build real de Amplify con el `build_spec` actual, dominio/CORS entre la rama `main` y la API, y prueba de navegador E2E (gate F4 reconocido en `AGENTS.md`).
- Costos: estimación de AWS Pricing Calculator y comportamiento de AWS Budgets/SNS en la cuenta real; el repositorio solo contiene la configuración de Terraform.

## 7. Estado de correccion (rama `fix/auditoria-qa-v2`)

Los 36 puntos de este documento fueron corregidos en la rama `fix/auditoria-qa-v2`.
Verificacion final: `pytest` y `unittest discover tests` 309 passed, `npm run
build` OK, `terraform fmt -check` y `terraform validate` OK (tambien en copia
limpia sin `dist/`), ASL renderizado con 18 estados como JSON valido y siete ZIP
regenerados por debajo de 250 MB.

1. `recetario_ambiente` extrae `datos["recetas"]` desde S3; prueba con la forma real de `data/recetario.json`.
2. `registrar_presentacion` consulta con `Query` sobre `pk` y escribe `fecha`; prueba con tabla falsa de clave compuesta.
3. `source_code_hash` usa `fileexists` condicional en todas las Lambdas; `terraform validate` pasa en copia limpia sin `dist/`.
4. `silver_merge.sql` y `silver_merge_mayorista.sql` usan `lpad` de dos digitos para mes y dia.
5. `gold.sql` calcula metricas con `kg` y `litro` mediante `FULL OUTER JOIN`, con `unidad` para excluir litros solo de la brecha.
6. `silver_mayorista` guarda `fecha_ingesta`, particiona por `year/month/day` y Gold alinea minorista y mayorista por fecha UTC de ingesta.
7. `expandir_alergia` y `grupos_alergia` en `cache_planes.py` excluyen por alimento y grupo (`lacteos`, `gluten`, `huevo`, frutos secos).
8. El historial del cliente se envia dentro de `<historial_no_confiable>` y el prompt lo declara dato no confiable.
9. `tema_de_dieta` usa terminos fuertes, frases de plan, contexto con umbral de dos terminos y saludos puros; `alimentacion` y `plan de negocios` tienen prueba.
10. Se ampliaron patrones medicos (incluye anemia y otros), el formulario avanzado expone embarazo, lactancia y condiciones medicas, y el validador valida sus tipos.
11. `alerta_salto` se calcula en `/precios` con `UMBRAL_ALERTA_SALTO` (0.30 por defecto, configurado en Terraform/SSM), se muestra en el dashboard y `docs/hallazgos_eda.md` y el ADR reflejan la politica vigente.
12. `validar_menu` valida el numero de dias del horizonte y el techo acumulado de gramos por alimento.
13. Los patrones de unidades reconocen `un`/`unidades` y multiplican el peso del paquete; pruebas nuevas.
14. `esquema_inesperado` de VTEX rechaza JSON que no sea lista; prueba nueva.
15. Step Functions ejecuta VTEX por tienda (`fuentes` generadas en Terraform y `Payload.$` en el Map); cada ejecucion hace 72 consultas en vez de 216 y conserva jitter 2-5 s y corte por tiempo.
16. Los techos de proteina se derivan de requerimientos bucketeados y `clave_plan` bucketiza `pisos_minimos` y `techos`; prueba de dos pesos en el mismo bucket.
17. `resolver_mga` recibe el objetivo original y las alternativas conservan su `objetivo`; prueba con `max_proteina`.
18. `construir_alimentos` expone `fecha_precio` y `edad_precio` por alimento y usa la edad mas antigua como aviso global; la lista de compras y el dashboard muestran antiguedad/fecha.
19. Silver aplica la clase de categoria VTEX (`PRODUCTO_CLASE`/`CLASE_CATEGORIAS`) sobre `categories`; se completo `PRODUCTO_CLASE` para los 72 alimentos.
20. `META#version` se escribe una vez por corrida, sin TTL; `/planes` usa `sin_ingesta` como version estable si no existe y la clave de cache usa `fecha = actual`.
21. `fecha_ingesta` se toma de `ingested-at` de Bronze (o particion UTC), los `MERGE` son idempotentes y usan `COALESCE` para SKU/presentacion nulos; mayorista incluye `fecha_ingesta`.
22. `gold.sql` filtra por anio de particion (`year` actual y anterior) y `silver_mayorista` ahora esta particionado.
23. Todos los modulos de `build_zips.py` fijan `PLATAFORMA_SOLVER`.
24. IAM: roles separados y logs acotados a la funcion, sin `dynamodb:Scan` en `planes`, sin `Resource="*"` en Athena de Step Functions y sin `dynamodb:PutItem` innecesario en Step Functions.
25. El formulario conserva `metasExtra` del trigger y las envia en objetivos compatibles; prueba de contrato.
26. La cache usa `fecha = actual` en la tabla y filtra por `expires_at`, por lo que la entrada de 24 h sobrevive la medianoche UTC.
27. Cubierto por el punto 10 (campos de alcance medico en el formulario).
28. `validar_entrada_chat` aplica `detectar_fuera_de_alcance` tambien al historial; prueba de condicion en historial.
29. `revisar_persona` rechaza booleanos y edad decimal; tambien se rechazan booleanos en metas, presupuesto, dias y gramos del menu.
30. Se eliminaron las 4 filas macro de `requerimientos`; el catalogo tiene 88 filas de micronutrientes de 22 grupos.
31. `docs/hallazgos_eda.md` se alineo con la politica de outliers/alerta, sin consolidar Papa Yungay; `docs/plan_frontend_evolucion.md` y `tasks_conversacional.md` usan TTL 365.
32. `Architecture.md` y `AGENTS.md` describen la licencia como uso con citacion y confirmacion de redistribucion pendiente F0, alineados con `docs/fuentes_legal.md`.
33. `Architecture.md` excluye Vivanda de las tiendas en alcance.
34. `AGENTS.md` aplica el piso de carbohidratos a todas las edades, igual que `Architecture.md` y el codigo.
35. Se actualizaron `tasks_fase2.md`, `tasks_fase3.md`, `tasks_conversacional.md` y `docs/decisiones_transform.md` (marcado historico).
36. Cubierto por el punto 20 (version por corrida y sin TTL).

Hallazgos adicionales mitigados en la misma rama:

37. `PRODUCTO_CLASE` no cubria los 29 alimentos candidatos nuevos; ahora cubre los 72 terminos del catalogo.
38. `listar_precios` calculaba `float(cambio_7d)` sin validar datos sucios de DynamoDB; ahora usa conversion segura.
39. `validador_trigger` aceptaba booleanos en metas, presupuesto y dias; ahora los rechaza y `validador_menu` rechaza gramos booleanos.
40. El alias de alergia `frutos secos` no estaba mapeado a `frutos_secos`; se agrego.

Pendientes externos (gates F0/F4 ya reconocidos): despliegue real en AWS, corrida de 7 dias de VTEX/SISAP con categorias reales, acceso en vivo a `deepseek.v3.2` y Bedrock Guardrails, build real de Amplify, ejecucion real de Athena sobre Iceberg con el nuevo esquema particionado y prueba de navegador E2E.
