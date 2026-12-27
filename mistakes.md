# Auditoría QA: discrepancias entre lo planificado y lo real

Alcance: `Architecture.md` y `AGENTS.md` comparados contra el código de `src/`, la
infraestructura de `infra/` y `.github/`, los datos de `data/`, el frontend de
`frontend/` y los tests de `tests/`. Estado auditado: commit `9bffb35` con los
cambios sin confirmar en `Architecture.md` y `AGENTS.md`. Este documento solo
registra problemas; no aplica correcciones.

Método: lectura de cada sección de ambos documentos, inspección de los archivos
implicados, ejecución de `python -m pytest -q` (213 passed) y una simulación con
el catálogo y el recetario reales para el flujo de `/planes`. Las rutas de AWS no
se pudieron ejecutar en vivo (no hay credenciales desplegadas); los bloqueantes
marcados como "en AWS" se deducen de la configuración de Terraform y del
contrato de boto3/Bedrock.

## 1. Bloqueantes

1. `/planes` falla al leer los archivos de `data/` dentro del ZIP Lambda.
   `src/api_planes.py` resuelve la ruta con `Path(__file__).resolve().parents[1]`
   en las líneas 42, 376 y 383. En el ZIP, `api_planes.py` queda en la raíz
   (`/var/task/api_planes.py`) y los datos en `/var/task/data/`; `parents[1]` es
   `/var`, así que busca `/var/data/catalogo_nutricional.json` y
   `/var/data/grupos_intercambio.json`. En local funciona porque el handler está
   dentro de `src/`; en Lambda lanza `FileNotFoundError` al generar el plan. La
   ruta por defecto del recetario (línea 42) tiene el mismo problema, aunque se
   evita si `RECETARIO_BUCKET` está definido.

2. `/conversacion` falla con el guardrail activo por un método inexistente.
   `src/chat_intake.py` línea 118 llama a
   `cliente.invoke_model_with_guardrail(...)` cuando `GUARDRAIL_ID` y
   `GUARDRAIL_VERSION` están presentes. En `boto3==1.43.40` (comprobado con el
   service model local) el cliente `bedrock-runtime` no tiene ese método; solo
   existe `invoke_model`, que recibe `guardrailIdentifier` y
   `guardrailVersion` como parámetros. `infra/producto.tf` define ambas
   variables en la Lambda `chat`, así que cada turno falla con `AttributeError`
   en AWS. Los tests no lo detectan porque usan un cliente falso con
   `invoke_model`. `Architecture.md` sección 5 y `AGENTS.md` citan
   `InvokeModelWithGuardrail` como mecanismo implementado.

3. El validador de menú rechaza incluso un menú perfecto construido con la
   canasta real. Dos causas en `src/validador_menu.py`:
   - Recalcula nutrientes con `valor * gramos / 100` (líneas 57-60) sin aplicar
     `(1 - desperdicio)`, mientras el solver calcula todo con el factor de
     desperdicio. Con datos reales (papa blanca 0.11, pollo 0.34, huevos 0.12)
     el menú siempre supera el aporte de la canasta y dispara
     `"{nutriente}: el menu declara ... y la canasta aporta ..."`.
   - Revisa los ingredientes de las 10 recetas recuperadas (líneas 69-75) y
     exige que todos estén en la canasta o sean abarrotes, aunque la receta no
     se haya usado en el menú. La recuperación filtra con `MINIMO_COINCIDENCIAS
     = 3` (`src/retrieval.py`), por lo que las recetas suelen tener ingredientes
     fuera de la canasta.
   Verificación: con el catálogo real, un adulto de 30 años, `min_costo` y un
   menú que usa exactamente los gramos de la canasta óptima, `validar_menu`
   devuelve `valido: False` con problemas del tipo
   `"receta usa ingrediente no solver: Pollo eviscerado"`. Efecto en producción:
   `redactar_menu` descarta los 2 intentos y todo plan queda como "plan sin
   narrativa". Contradice `Architecture.md` 3.3 (desperdicio aplicado), 6.5
   (validador de menú) y el ADR "External audit remediation".

4. La tabla externa de staging no ve los Parquet que escribe Silver y el
   pipeline nunca registra particiones nuevas. `src/silver_lambda.py` línea 332
   escribe en `staging/{fuente}/year=.../month=.../day=.../hour=.../hash.parquet`
   (y `staging_mayorista/{fuente}/...`), mientras `sql/staging_ddl.sql` declara
   `LOCATION 's3://REEMPLAZAR-BUCKET-STAGING/staging/'` con particiones
   `year/month/day/hour` directamente bajo `staging/`. El nivel `{fuente}` no
   coincide con el layout Hive esperado. Además, no existe ningún paso de
   `MSCK REPAIR TABLE` ni `ALTER TABLE ... ADD PARTITION` en
   `infra/stepfunctions.asl.json`, en SQL ni en scripts; el propio comentario de
   `staging_ddl.sql` dice que hay que ejecutarlo tras cada carga. Resultado: los
   `MERGE` de `silver_merge.sql` y `silver_merge_mayorista.sql` leen cero filas.
   Contradice `Architecture.md` 3.3 y F2 ("pipeline unattended").

5. El recetario nunca se sube a S3. `infra/recetario.tf` solo crea el bucket,
   las políticas de bloqueo y el cifrado; no hay `aws_s3_object` ni paso en
   `docs/despliegue_f0.md` que cargue `data/recetario.json` en la clave
   `recetario.json`. `api_planes.recetario_ambiente()` (líneas 33-38) lee ese
   objeto de `RECETARIO_BUCKET` cuando la variable está definida (lo está en
   `infra/producto.tf`). En AWS `get_object` lanza `NoSuchKey` al narrar el
   menú, después del solver. Contradice `Architecture.md` 2 (Recipes: S3) y 6.5,
   y el ADR "recipes served from S3".

6. La política IAM del rol `scrapers`, usado por Silver, no permite las lecturas
   que el propio Silver hace. `src/silver_lambda.py` llama a
   `list_objects_v2` y `get_object` sobre el bucket `staging` para el historial
   de outliers (líneas 247 y 255), y a `get_item` sobre DynamoDB en
   `registrar_presentacion` (línea 387). `infra/iam.tf` solo concede
   `ListBucket/GetObject` en `bronze`, `PutObject` en `bronze` y `staging`, y
   `PutItem` en DynamoDB. En AWS las lecturas de historial y el chequeo de
   cambio de presentación fallan con `AccessDenied`. El ADR "IAM least
   privilege audit gap" afirma que la política ya concede lo necesario.

7. El rol de Step Functions no tiene permisos completos para la integración
   síncrona de Athena. `infra/lakehouse.tf` líneas 126-137 solo concede
   `athena:StartQueryExecution`, `athena:GetQueryResults` y
   `athena:StopQueryExecution`. La integración
   `arn:aws:states:::athena:startQueryExecution.sync` requiere también
   `athena:GetQueryExecution`, y el ejecutor necesita permisos sobre el bucket
   de resultados y el catálogo Glue (lectura de tablas de staging/Silver/Gold).
   Ninguno está en la política. Los estados `EjecutarMergeSilver`,
   `EjecutarMergeMayorista`, `LimpiarGold`, `ConstruirGold` y `ConsultarGold`
   fallarían en AWS; el único test relacionado (`tests/test_lakehouse_sql.py`)
   no evalúa IAM.

8. La vista de alternativas del frontend se rompe al elegir una alternativa.
   `src/api_planes.py` (`renarrar_alternativa`) devuelve `estado` igual a
   `alternativa_1`, `alternativa_2`, etc., que es lo que produce MGA en
   `src/solver.py`. `frontend/app/planificador/page.tsx` línea 131 define
   `esInfactible(plan) { return !plan.estado.startsWith("optimo"); }`; para
   cualquier alternativa esto da `true` y oculta las pestañas mostrando "Sin
   canasta factible con estas metas". Contradice `Architecture.md` 6.8 y el ADR
   "Dish re-proposal without solver" / "Variety by MGA" (mostrar todas las
   alternativas y narrar la elegida).

## 2. Altos

9. Un objetivo con operador `<=` elimina la banda inferior del 90 % para
   nutrientes sin piso configurado. En `src/solver.py` líneas 111-115, cuando
   un nutriente está en `metas` con `<=`, solo se agrega `aporte <= valor` y
   `aporte >= piso_minimo`. `piso_minimo` solo existe para carbohidrato y grasa
   (`derivar_pisos_y_techos` en `api_planes.py`); para kcal, proteína, hierro,
   calcio, vitamina A y vitamina C vale 0. Por ejemplo, una meta `proteina <= X`
   o `kcal <= Y` (Y ya recortado al déficit máximo del 20 %) permite que el
   solver baje el aporte hasta lo que exijan las demás restricciones, sin el
   mínimo del 90 % ni protección de proteína basal. Contradice
   `Architecture.md` 5 ("Baseline nutrition with tolerances: each nutrient
   between 90 % and 110 %", "never below safety floors") y `AGENTS.md` Optimizer
   Rules. No hay test que cubra un techo por debajo de la banda para esos
   nutrientes.

10. Las Bedrock Guardrails no se aplican a la narrativa del menú y no tienen
    temas denegados. `src/api_planes.py` líneas 132-138 (`llamar_bedrock`) usan
    `invoke_model` sin `guardrailIdentifier`; la Lambda `planes` recibe
    `GUARDRAIL_ID` y `GUARDRAIL_VERSION` en `infra/producto.tf` pero no los usa.
    `Architecture.md` 5 y 6.7, y el ADR "Anti-injection defence in layers",
    dicen que Guardrails se aplica al chat y a la narrativa del menú. Además
    `infra/guardrail.tf` solo configura `content_policy_config` (HATE, INSULTS,
    MISCONDUCT, PROMPT_ATTACK); no hay `topic_policy_config` con temas denegados,
    aunque ambos documentos describen "denied topics outside the diet scope".
    Como el código de chat tampoco puede ejecutarse con guardrail (punto 2), la
    capa 3 no está operativa en ningún rol. La política IAM solo concede
    `bedrock:InvokeModel`; la documentación de AWS para aplicar guardrails en
    `InvokeModel` incluye `bedrock:ApplyGuardrail` (y `GetGuardrail`), que
    tampoco están concedidos: verificarlo en la ventana F0.

11. Los candidatos nuevos de intercambio nunca tendrán precio. El scraping VTEX
    itera solo sobre `TERMINOS` (`src/scraper_vtex.py` línea 105), y
    `src/catalogo.py` tiene 43 términos, todos de los alimentos originales. De
    los 62 nombres candidatos únicos de `data/grupos_intercambio.json`, 61 están
    en el catálogo: 35 tienen término de búsqueda y 26 no (Aceite de girasol,
    Aceite de maíz, Acelga, Arracacha, Brócoli, Cerdo, Col, Coliflor, Frejol
    california, Frejol castilla, Frejol negro, Higado de pollo, Kiwicha, Leche
    en polvo, Leche fresca, Mandarina, Melón, Pan de molde, Papa canchan,
    Papaya, Pavo, Pepino, Piña, Res, Sandía y Tarhui). Además, `Chancaca` no
    está en el catálogo. En total, 27 candidatos únicos carecen de término de
    búsqueda. Como el scrapeador no los consulta, `construir_alimentos` los
    excluye por "sin precio en DynamoDB". `Architecture.md` 5 (bloque "Exchange
    slots") y `AGENTS.md` afirman que "prices for the new candidates arrive with
    the next ingestion run". También la cifra de "~80x3 queries per run" de
    `AGENTS.md` no coincide: son 43 términos por tienda configurada (129
    consultas con las 3 tiendas de `terraform.tfvars.example`), y no crece con
    los candidatos nuevos.

12. Dos alimentos del catálogo y de las ranuras están bloqueados por la lista
    de exclusión de entidades. `src/entidades.py` líneas 8-13 y 51 descartan
    cualquier nombre que contenga "bonito" o "papa canchan", pero el catálogo
    contiene "Pescado bonito" y "Papa canchan", y la ranura `tuberculos` incluye
    "Papa canchan" como candidata. `resolver_entidad` devuelve `None` para ambos,
    así que siempre van a cuarentena y nunca reciben precio. Contradice
    `Architecture.md` 4 y el ADR de desperdicios (mencionan a bonito como
    alimento de la canasta con factor 0) y la afirmación de que las ranuras
    tienen candidatos cargados.

13. El contrato del trigger no incluye los campos que usa el filtro de alcance.
    `src/validador_trigger.py` (`revisar_alcance`) solo declina embarazo,
    lactancia o condiciones médicas si `persona` trae `embarazo`, `lactancia` o
    `condiciones_medicas`. El contrato descrito en `Architecture.md` 6.2,
    `AGENTS.md` (Trigger contract) y las instrucciones de `src/chat_intake.py`
    (`INSTRUCCIONES`) solo piden en `persona`: edad, sexo, peso_kg,
    estatura_cm y actividad. El modelo no tiene instrucción de emitir esos
    campos, así que el filtro determinista de alcance depende de datos no
    contractuales. Si el modelo no los incluye, el validador no detecta el caso
    y el trigger llega al solver.

14. La capa de defensa anti-inyección tiene brechas frente a lo documentado:
    - No existe alerta de EventBridge por pico de tasa de rechazo. Solo hay
      `print` de eventos `guardrail_rechazo` y `guardrail_salida_rechazo`
      (`src/chat_intake.py` líneas 141 y 206); `infra/observability.tf` no tiene
      metric filter ni regla de alarma. `Architecture.md` 5 (Layer 6) y
      `AGENTS.md` exigen la alerta.
    - La lista blanca de tema dieta (`TEMAS_DIETA` en `src/guardrails.py`) es
      búsqueda de subcadenas. Un primer mensaje humano normal como "Hola",
      "Buenas" o "Buenos días" no contiene ninguna palabra y recibe la respuesta
      fija de fuera de alcance sin llamar al modelo. A la inversa, palabras muy
      genéricas ("sol", "quiero", "puedo", "tengo", "plan", "persona") hacen
      pasar mensajes fuera de tema.
    - `Architecture.md` 5 (Layer 1) menciona normalización de homoglifos
      cirílicos; `normalizar_entrada` solo aplica NFC, quita caracteres
      invisibles y etiquetas Unicode; no pliega homoglifos cirílicos.
    - El límite de estado documentado es "10 messages of state"; el servidor
      trimea a `MAX_MENSAJES_EN_ESTADO = 10` (`chat_intake.py` línea 16) pero
      `validar_entrada_chat` acepta hasta `MENSAJES_ESTADO_MAX = 24`
      (`guardrails.py` línea 6), constante distinta de la documentada.

15. El techo de grasa del 35 % de energía no se aplica. `data/seguridad_config.json`
    define `grasa_pct_energia_max: 0.35`, pero ninguna función lo lee;
    `derivar_pisos_y_techos` solo usa `grasa_pct_energia_min` como piso y
    `limites_superiores` (hierro, calcio, vitamina A, C). Para `min_costo` la
    banda 90-110 % sobre el 25 % queda por debajo de 35 %, pero una meta
    `grasa >=` (nutriente permitido en `META_NUTRIENTES`) puede superar el 35 %.
    `Architecture.md` 4 fija "Fat 20 to 35 percent of energy".

16. El campo de disponibilidad VTEX parece incorrecto y puede vaciar Silver.
    `src/silver_lambda.py` línea 54 lee
    `oferta.get("Availablity") == "available"`; la grafía `Availablity` no
    corresponde al nombre estándar del campo de disponibilidad de VTEX
    (confirmar contra la respuesta real en F0), y el fixture de
    `tests/test_silver_lambda.py` reproduce la misma cadena. Si la respuesta
    real no trae `"Availablity": "available"`, todos los registros quedan
    `disponible = false` y `silver_merge.sql` los filtra con
    `disponible = true`, dejando Silver y Gold vacíos. Es un riesgo no
    verificable en local; queda como bloqueante potencial por confirmar con una
    respuesta real en F0, no como un fallo confirmado.

17. El historial `HIST#` no puede alimentar la vista "Año" del dashboard.
    `sql/carga_dynamodb.sql` solo selecciona `fecha = current_date`, y
    `src/dynamodb_loader.py` inserta únicamente esa fila diaria en `HIST#`.
    `Architecture.md` 3.5/5/7 y `AGENTS.md` venden la serie con granularidad
    Día/Mes/Año (365 días) y "daily price history from Gold". Con TTL de 90 días
    y sin backfill desde Gold/Silver, la serie nunca supera 90 puntos y empieza
    vacía al desplegar, aunque Gold ya tenga meses de historia reconstruida cada
    día. Además `leer_historia` (`api_planes.py`) usa `between(desde, hasta)` con
    `desde = hoy - dias`, lo que devuelve `dias + 1` fechas posibles.

## 3. Medios

18. Las alergias del caché no se agregan en buckets. `token_alergias` en
    `src/cache_planes.py` hashea cada alergia normalizada exacta (SHA-256 de 10
    hex). `Architecture.md` 6.9 y el ADR "Allergies aggregated in the cache key"
    dicen que las alergias se agregan en buckets; hoy "mani" y "maní" coinciden
    por normalización, pero variantes como "maní" vs "cacahuate" o "huevo" vs
    "huevos" generan claves distintas y reducen el acierto de caché.

19. La clave de caché no incluye todos los parámetros que entran al solver ni
    una versión real de precios. `clave_plan` incluye requerimientos, objetivo,
    metas, presupuesto, alergias, días y `version_precios`, pero el solver
    también recibe `ranuras` (contenido de `grupos_intercambio.json`),
    `margen_abarrote`, `perfil`, `pisos_minimos` y `techos` derivados de
    configuración. Cambiar los rangos de ranuras, la configuración de seguridad
    o el margen dentro de las 24 h sirve un plan viejo de caché. Además
    `version_precios` es la fecha máxima de `PRICE#` (`YYYY-MM-DD`), no la
    corrida: la ingesta de las 21:00 del mismo día no invalida el plan generado
    a las 05:00. `Architecture.md` 6.9 exige "every parameter that enters the
    solver plus the price version (ingestion date)".

20. La re-narración y el reintento de narrativa no consumen cupo diario. En
    `plan()` el chequeo de caché (y la llamada a `renarrar_alternativa`, que
    invoca Bedrock) ocurre antes de `contador_quota`. Pedir
    `narrar_alternativa` o `reintentar_narrativa` con una nota distinta repite
    llamadas a Bedrock sin incrementar `QUOTA#{fecha}`. `Architecture.md` 6.10
    dice que el cupo global cuenta "chat turns and generated plans", y la cuota
    existe para acotar el costo variable de Bedrock.

21. El límite de turnos por conversación es inalcanzable en la práctica y el
    estado se recorta antes. El servidor guarda solo `MAX_MENSAJES_EN_ESTADO =
    10` mensajes (5 de usuario, `chat_intake.py` línea 216), mientras
    `MAX_TURNOS = 10` (línea 15) y `Chat.tsx` usa `MAX_TURNOS_CHAT = 5`. Con
    estado de 10 mensajes ya no quedan turnos de usuario para llegar a 10; el
    límite efectivo es perder el historial a los 5 turnos. Además, cuando
    `validar_entrada_chat` rechaza un mensaje (inyección, fuera de tema,
    estado inválido), la respuesta devuelve `turnos: 0` y `estado: {mensajes:
    []}` (líneas 143-150), borrando la conversación del cliente y sumando 0
    turnos. `Architecture.md` 6.10 y `AGENTS.md` fijan "1000 characters per
    message, 10 messages of state" y límite de turnos coherente.

22. Las presentaciones por unidad, atado o pack sin peso nunca llegan a Silver.
    `validar_con_columna` (`src/silver_lambda.py` líneas 180-197) exige
    `precio_por_kg` o `precio_por_l` no nulo; `src/presentaciones.py` devuelve
    `peso = None` para productos vendidos por unidad sin peso explícito (huevos
    por unidad, pan por unidad, lechuga atada, packs sin peso de Vivanda según
    `docs/hallazgos_eda.md`). Esos registros van a cuarentena como no
    comparables. `Architecture.md` 3.3 dice "Rules by type: mesh bag, bag, bulk,
    unit, pack", y el catálogo incluye Huevos; falta el catálogo de factores de
    conversión para unidades que el propio EDA identifica como obligatorio y que
    no figura entre las decisiones abiertas de `Architecture.md` 4.

23. La brecha mayorista-minorista de Gold no aplica factores explícitos de
    presentación ni margen. `sql/gold.sql` calcula
    `brecha_mayorista_min = precio_min_retail / mayorista_min - 1` con
    `COALESCE(precio_por_kg, precio_por_l)` y sin margen ni factor. Contradice
    `Architecture.md` 3.4 ("Wholesale-retail gap adjusted by explicit
    presentation and margin factors"). Además mezcla precios por litro con
    mayorista por kg en el mismo cálculo.

24. Los datos de requerimientos no cuadran con "22 grupos". El catálogo
    `data/catalogo_nutricional.json` tiene 25 etiquetas de grupo y 116 filas;
    incluye tres etiquetas que el código no usa (`nino_varon_7`, `nina_mujer_5`,
    `adulto_varon_30_59`). `src/requerimientos.py` mapea 22 grupos y
    `Architecture.md`/`AGENTS.md` declaran 22 grupos cargados. No rompe el
    cálculo (el código usa su propia tabla de nombres), pero el dato publicado
    como fuente de revisión nutricional está sucio. También "Chancaca" aparece
    en `data/grupos_intercambio.json` y no existe en el catálogo.

25. Cuatro alimentos del catálogo son siempre excluidos por composición
    incompleta sin que los documentos lo adviertan. `tests/test_real_catalogo.py`
    fija `SIN_COMPOSICION = {Espinaca, Pescado bonito, Leche evaporada, Huevos}`;
    `construir_alimentos` los descarta con "composicion incompleta". Los
    documentos presentan 72 alimentos en el catálogo, mencionan a Leche
    evaporada entre los sustitutos de la ranura `lacteos_huevos` y a bonito con
    factor de desperdicio, sin indicar que no son utilizables por el optimizador.
    La ranura `lacteos_huevos` pierde a Leche evaporada y la de verduras a
    Espinaca.

26. El frontend difiere de `Architecture.md` 7 y `AGENTS.md` en varios puntos:
    - "sustitutos baratos" en el dashboard no existe en ningún componente
      (búsqueda de "sustitut" sin resultados en `frontend/`).
    - La confirmación muestra requerimientos diarios puntuales, no un
      "rango kcal" derivado (la banda 90-110 % no se presenta).
    - `MenuSemanal.tsx` no muestra pasos de preparación; `AGENTS.md` define la
      narrativa como "meals per day, ingredients, grams, steps" y el prompt de
      `redactar_menu` solo pide días, comidas e ingredientes.
    - El límite de "3 oraciones y hasta 3 opciones" del chat solo está en el
      prompt (`INSTRUCCIONES`); no hay validación determinista ni test de
      longitud de respuesta. El test solo comprueba que el texto del prompt
      contiene esas frases.

27. El build de Amplify tiene una configuración a verificar. `infra/amplify.tf`
    define `AMPLIFY_MONOREPO_APP_ROOT = "frontend"`, `preBuild` con
    `cd $AMPLIFY_MONOREPO_APP_ROOT && npm ci`, y `artifacts.baseDirectory =
    "frontend/out"`. Con `AMPLIFY_MONOREPO_APP_ROOT` activo, Amplify ejecuta en
    la raíz de la app (`frontend/`) y `baseDirectory` podría resolverse relativo
    a esa raíz; "frontend/out" pasaría a apuntar a `frontend/frontend/out`. Es
    un riesgo no verificable en local sin desplegar; queda como abierto para la
    ventana F0 y corregir según el comportamiento observado.

28. CI/CD incompleto frente a `Architecture.md` 2 y `AGENTS.md` (Fixed
    Technical Decisions). `.github/workflows/ci.yml` solo ejecuta
    `python -m unittest discover tests -v` en push a `main`/PR y
    `terraform fmt -check`. No hay `terraform validate`/`plan`, ni build del
    frontend, ni workflow de despliegue (CD), ni archivo de variables para
    `prod`; `AGENTS.md` reconoce "promotion to prod" como pendiente de F4, pero
    los documentos venden "CI/CD con GitHub Actions" y dos ambientes.

29. Faltan tests exigidos por los propios documentos:
    - "Cache: verify that two different persons in the same bucket receive a
      plan that meets both requirements, with the objective type in the key":
      solo hay test de igualdad de claves (`test_api_planes.py,
      test_clave_de_cache_agrupa_mismo_bucket_y_tildes`), no de dos personas
      resueltas por el solver con sus requerimientos.
    - No hay tests end-to-end del frontend (F4 los exige; pendiente reconocido).
    - Los tests de `redactar_menu`/`plan()` no cubren el validador con
      desperdicio real ni recetas con ingredientes fuera de la canasta.
    - Los tests de chat simulan un cliente sin `invoke_model_with_guardrail`,
      por lo que el bloqueante 2 pasa desapercibido.
    - No hay tests de IAM, layout de staging, subida a S3 del recetario ni del
      bug de alternativas en el frontend.

## 4. Menores, legado y verificación recomendada

30. Control de tráfico de scrapers: `Architecture.md` 3.1 y `AGENTS.md`
    indican "batches of 50" y "restricted basket categories". El scraper VTEX
    no agrupa de 50 (usa `INGESTA_RESULTADOS = 19` en el ejemplo) ni aplica la
    lógica de categorías del script legado `src/ingesta.py` (`CLASE_CATEGORIAS`).
    Sí restringe el universo de búsqueda a los 43 términos fijos de `TERMINOS`,
    que recorre en todas las tiendas configuradas.

31. Schema change en SISAP: VTEX tiene chequeo explícito
    (`esquema_inesperado`), SISAP solo alerta cuando `parsear_tabla` devuelve
    vacío; un cambio de estructura HTML que devuelva filas sin productos o
    precios puede pasar como "sin resultados" y no distinguirse de schema
    change. `Architecture.md` 9 pide alerta por 0 filas o cambio de schema.

32. Archivos legados fuera del plan AWS siguen en el repositorio: `src/ingesta.py`,
    `src/db.py`, `src/sisap.py`, `src/transform.py`, `src/auditoria.py`,
    `src/eda.py`, `sql/esquema_solver.sql`, `sql/esquema_mayorista.sql`
    (SQL Server/pyodbc) y `PERFILES` (`ahorro`, `alta_proteina`) en
    `src/solver.py`, aunque `Architecture.md` dice que los perfiles fueron
    reemplazados por la lista blanca de objetivos. No afectan el pipeline AWS
    pero confunden el alcance.

33. `src/catalogo_loader.py` usa `date.today()` en hora local, no UTC, para la
    fecha del ítem `NUTRI#`. El resto del pipeline usa fecha UTC.

34. `src/validador_trigger.py` (`validar_metas`) guarda las metas en un
    diccionario por nutriente; si llegan dos metas del mismo nutriente (por
    ejemplo `proteina >=` y `proteina <=`), la última pisa a la primera sin
    aviso.

35. `src/api_planes.py` `listar_precios` escanea la tabla completa con
    `Attr(...).begins_with` tres veces (PRICE, NUTRI, META) en cada carga del
    dashboard; no es una discrepancia funcional pero crece con el histórico y
    conviene vigilar el costo/tiempo cuando `HIST#` acumule meses.

36. `AGENTS.md` dice que la ingesta crece a "about 80x3 queries per run for the
    new terms"; el número real es 43 términos por tienda configurada (129 con
    las 3 tiendas del ejemplo), y esos términos nuevos no existen (ver punto
    11).

37. `Architecture.md` 9 mantiene "Legacy household-of-4 tests remain as
    regression until the solver migrates to person-level scope": el test
    `test_hogar_de_4` existe en `tests/test_solver.py`, pero el solver ya opera
    a nivel persona (`escala_hogar` solo se usa para escalar topes por días); la
    nota del documento está desactualizada.

38. `docs/despliegue_f0.md` describe el apply de F0 con "1 bucket S3 ... 4
    schedules, 12 parámetros SSM", mientras la infraestructura actual tiene
    varios buckets (bronze, staging, lakehouse results, recetario), 2 schedules,
    Lambdas de F2/F3/F4 (planes, chat, silver, loader, catalogo) y más
    parámetros. El runbook no refleja el estado real de Terraform.

## 5. Verificado sin problema

- Suite local: `python -m pytest -q` da 213 passed (unittest discover en CI es
  coherente con el estilo de tests).
- `scripts/build_zips.py` incluye los módulos que importan los handlers
  (`guardrails`, `presentaciones`, etc.) y `dist/` contiene esos módulos; el
  defecto del punto 1 es de resolución de rutas, no de empaquetado.
- La caché usa el valor del bucket en requerimientos, metas y presupuesto del
  solver (corregido respecto del `mistakes.md` anterior de git), filtra por
  `expires_at` en lectura y usa `expires_at` en DynamoDB/loader/Silver.
- `_escanear`, `dynamodb_loader` y `leer_historia` paginan con
  `LastEvaluatedKey`/`NextToken`; el loader lee todas las páginas de Athena.
- `silver_merge.sql` y `gold.sql` filtran `disponible = true`; las alertas de
  cuarentena, presentación y 0 filas existen; `registrar_freshness` solo se
  llama cuando hay válidos.
- Catálogo: 72 alimentos, 24 con desperdicio real, `energia_por_edad` con 264
  filas, 116 recetas (rango 100-300); `grupos_intercambio.json` tiene 8 ranuras.
- Mapeo mayorista: 29 filas en `sql/mapeo_mayorista.sql`.
- Frontend: grafico SVG propio sin librerías, selector Día/Mes/Año, tienda y
  frescura por fuente, estado vacío, descargo no médico en el layout, columna
  kcal por alimento, pestaña de menú y pestaña de alternativas; `contexto_plan`
  se delimita y descarta.
- `sql/silver_merge.sql` filtra por fecha UTC actual y el pipeline usa fechas
  UTC en `fecha_ingesta`, `current_date` y carga DynamoDB.
- El mosaico de objetivos del frontend muestra los 5 objetivos clásicos
  (`OBJETIVOS_MOSAICO`) y el formulario expone los 8 objetivos de la lista
  blanca; la tabla de precios ordena por `Math.abs(cambio_7d)` descendente,
  como describen los documentos.

## Estado de corrección (rama `docs/corregir-mistakes`)

Los 38 puntos quedaron corregidos en código, infraestructura, datos, frontend,
docs y tests. Verificación local: `245 passed`, `unittest discover` OK, `npm run
build` OK, `terraform validate` OK y `terraform fmt -check` OK. Queda pendiente
confirmar en AWS/F0 lo que requiere credenciales: disponibilidad real de VTEX,
Amplify monorepo, guardrail en vivo, alertas SNS y costos.
