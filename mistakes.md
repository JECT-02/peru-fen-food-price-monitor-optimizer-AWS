# Auditoria QA: discrepancias entre lo planificado y lo real

Alcance: `Architecture.md` y `AGENTS.md` comparados contra el codigo de `src/`, la
infraestructura de `infra/`, los workflows de `.github/`, el SQL de `sql/`, los datos
de `data/`, el frontend de `frontend/` y los tests de `tests/`. Estado auditado:
`main` en el commit `4732e14` (incluye el PR #32). Fecha de la revision: 2026-12-27.
Este documento solo registra hallazgos; no aplica correcciones.

Metodo: lectura de cada seccion de ambos documentos, inspeccion de los archivos
implicados, ejecucion local de `python -m pytest -q`, `python -m unittest discover
tests`, `terraform -chdir=infra validate`, `terraform -chdir=infra fmt -check
-recursive` e inspeccion de los ZIP de `dist/`. Las rutas de AWS no se pudieron
ejecutar en vivo; los hallazgos de despliegue se deducen de la configuracion de
Terraform, del contrato de boto3/Bedrock y de los paquetes ZIP.

Resultado local de la suite al momento de la auditoria: `244 passed, 1 failed`
(el fallo es el test de `tests/test_precios.py` descrito en el punto 18). El
estado posterior a las correcciones se registra al final del documento.

## 1. Bloqueantes

1. `terraform plan` falla por claves ausentes en `var.config`.
   `infra/producto.tf` lineas 21-24 referencia `var.config.MARGEN_ABARROTE`,
   `var.config.QUOTA_DIARIA`, `var.config.MGA_K` y `var.config.MGA_DELTA`.
   Esas cuatro claves no existen en `infra/terraform.dev.tfvars` (lineas 7-20),
   `infra/terraform.prod.tfvars` (lineas 7-20) ni en el `infra/terraform.tfvars`
   local; solo aparecen en `infra/terraform.tfvars.example` (lineas 21-24).
   En Terraform, indexar un mapa con una clave ausente es un error de evaluacion
   que aparece en `plan`/`apply`, no en `validate`. El `validate` local pasa, pero
   el plan del runbook F0 (`docs/despliegue_f0.md`) y el workflow
   `.github/workflows/deploy.yml` fallan antes de crear recursos. Consecuencia:
   bloquea el despliegue de `dev` y la promocion a `prod`.

2. El ZIP de `/conversacion` no incluye `pulp` y falla al importar en AWS.
   `scripts/build_zips.py` lineas 50-59 empaqueta el handler `chat_intake.py` con
   los modulos `quota.py`, `validador_trigger.py`, `requerimientos.py`,
   `solver.py` y `guardrails.py`, y con `dependencias: []`.
   `src/chat_intake.py` importa `src.validador_trigger` (linea 15),
   `src/validador_trigger.py` importa `src.solver` (linea 6) y `src/solver.py`
   importa `pulp` en la linea 1. El `dist/chat.zip` actual mide 0.2 MB sin
   comprimir y no contiene `pulp` ni `highspy`. En Lambda, el primer import de
   `/conversacion` lanza `ModuleNotFoundError: No module named 'pulp'`; todos los
   turnos de chat fallan y el frontend no puede iniciar la conversacion. El test
   `tests/test_build_zips.py` solo verifica importaciones `src.*` y no valida
   dependencias de terceros, por lo que el defecto pasa desapercibido en CI.

3. El despliegue continuo de Terraform no tiene backend remoto.
   `infra/providers.tf` no declara bloque `backend` (lineas 1-9), por lo que el
   estado queda en el disco del runner. `.github/workflows/deploy.yml` ejecuta
   `terraform init` dentro de un runner efimero de GitHub Actions (lineas 37-42);
   cada ejecucion arranca sin estado previo y vuelve a intentar crear todos los
   recursos existentes, o pierde el estado entre aplicaciones. El workflow de
   despliegue manual a `dev`/`prod` no es operativo como CI/CD de dos ambientes
   hasta definir un backend persistente y controlar el estado.

## 2. Altos

4. Las alergias y exclusiones con tilde no coinciden con el catalogo.
   `src/api_planes.py` (`ids_excluidos`, lineas 112-124) compara subcadenas tras
   `.lower()`, sin quitar tildes. Los nombres del catalogo no llevan tildes
   (`Platano`, `Azucar comercial`, `Aji fresco`, `Higado de pollo`, `Pina`,
   `Limon`, `Brocoli`), mientras el trigger acepta texto libre con tildes. Se
   verifico en local: `ids_excluidos([{"id":..., "nombre":"Platano"}, ...],
   ("platano con tilde",), ())` y `("azucar con tilde",)` devuelven tupla vacia.
   Una alergia o exclusion declarada con tilde no se aplica, y la canasta puede
   incluir el alimento aunque sea una restriccion dura.

5. `max_proteina` sin meta explicita no maximiza hasta el techo de seguridad.
   `src/validador_trigger.py` lineas 152-158 agrega automaticamente una meta
   `proteina >= requerimiento` cuando el objetivo es de maximizacion y el
   usuario no envia meta; el requerimiento basal es `0.8 g/kg` por
   `requerimientos_persona`. En `src/solver.py` lineas 102-108, una meta `>=`
   sin `techo_config` limita el aporte a `max(1.10 * requerimiento, valor)`.
   Para `max_proteina` sin meta eso fija el techo en `0.88 g/kg`, aunque
   `data/seguridad_config.json` define `proteina_meta_g_por_kg_max: 2.2` y
   `Architecture.md` 4/5 describe rangos de meta de proteina y techo de
   seguridad del nutriente maximizado. El mosaico del frontend envia una meta
   explicita de 2.0 g/kg y evita el problema, pero la API o el formulario
   avanzado con la meta vacia devuelven una canasta que no aprovecha el rango
   de proteina alto. `max_hierro`, `max_calcio`, `max_vitamina_a` y
   `max_vitamina_c` si usan `limites_superiores` como techo.

6. El validador de menu solo acota por arriba y puede omitir parte de la canasta.
   `src/validador_menu.py` lineas 68-115 rechaza excedentes de gramos, costo y
   nutrientes, pero no exige un minimo de uso ni que el menu cubra la canasta
   completa. El test `tests/test_producto.py` lineas 78-94 confirma que un menu
   con 900 g de una canasta de 1000 g pasa como valido. Ademas
   `receta_usada` (lineas 23-27 y 94-102) solo valida los ingredientes de una
   receta si el nombre de la receta es subcadena del nombre de una comida; si el
   modelo renombra el plato, la revision de ingredientes de la receta se omite.
   `pasos` se valida solo si viene presente (lineas 55-59), aunque
   `AGENTS.md` define la narrativa con pasos. `Architecture.md` 6.5 describe un
   validador que comprueba ingredientes y gramos contra el solver y recalcula
   costo y nutricion; hoy puede aceptar un menu que deja sin usar parte de la
   lista de compras.

7. Un presupuesto de cero se acepta y se convierte en "sin presupuesto".
   `src/validador_trigger.py` lineas 196-207 acepta `presupuesto_semanal = 0`
   (solo rechaza negativos). En `src/api_planes.py` lineas 370-371
   `presupuesto_bucket = bucket(presupuesto, ...) if presupuesto else None`
   evalua `0.0` como falso y pasa `None` al solver; `src/cache_planes.py` linea
   116 hace lo mismo en la clave. El solver ejecuta sin tope de costo y devuelve
   una canasta que supera el presupuesto declarado. El frontend no permite 0,
   pero la API publica si lo admite.

8. Bronze no guarda las respuestas que el pipeline descarta.
   `src/scraper_vtex.py` lineas 116-126 y `src/scraper_sisap.py` lineas 91-103
   no escriben en Bronze cuando la respuesta viene vacia, sin resultados o con
   esquema inesperado; tampoco se guardan respuestas con codigo HTTP distinto de
   200/206. `Architecture.md` 2 y 3.2 definen Bronze como la respuesta exacta de
   cada extraccion, sin transformar, con metadatos (fuente, timestamp, codigo
   HTTP, hash). Los eventos de alerta no quedan respaldados por el crudo en
   Bronze, lo que impide reproducir o auditar el incidente desde el dato fuente.

9. El monitoreo de rechazos no cubre las intervenciones de Bedrock Guardrails ni
   la narrativa. `infra/observability.tf` lineas 46-71 crea un metric filter solo
   sobre el log group `chat` y solo con los eventos `guardrail_rechazo` y
   `guardrail_salida_rechazo`. `src/chat_intake.py` lineas 129-132 devuelve
   `None` cuando Bedrock responde `INTERVENED` sin imprimir ningun evento; el
   handler cae al texto por defecto y ese bloqueo no cuenta. En
   `src/api_planes.py` lineas 150-156 y 187-188 la narrativa usa el guardrail,
   pero sus rechazos tampoco se registran ni tienen log group cubierto. La capa
   6 de `Architecture.md` 5 y el "rejection-rate monitoring" de `AGENTS.md` no
   miden una parte relevante de los rechazos.

10. El control de trafico de scrapers no cumple "batches of 50" y el tiempo
    limite de VTEX queda justo. `Architecture.md` 3.1 y `AGENTS.md` fijan
    "batches of 50"; `src/scraper_vtex.py` lineas 104-131 recorre los 72 terminos
    de `src/catalogo.py` por cada tienda configurada (216 consultas con 3
    tiendas) en secuencia, sin lotes, y solo aplica jitter despues de un bronce
    escrito exitoso; los fallos y las respuestas descartadas no duermen. Con el
    jitter de 2 a 3 segundos de `infra/terraform.dev.tfvars` y el timeout de 900
    segundos de `infra/lambdas.tf`, el presupuesto de espera queda en 432 a 648
    segundos sin contar latencia, reintentos ni `time.sleep` de backoff
    (`src/vtex_core.py` linea 26, hasta 2+4+8 segundos por consulta fallida).
    Existe riesgo de timeout en la corrida real; debe verificarse en F0.

11. La brecha mayorista-minorista de Gold no usa factores reales y los cambios
    usan filas, no dias. `sql/gold.sql` lineas 40-44 hace `CROSS JOIN` con
    `factor_presentacion = 1.0` y `factor_margen = 1.0` fijos; no hay fuente,
    configuracion ni tabla de factores. `Architecture.md` 3.4 pide la brecha
    ajustada por factores explicitos de presentacion y margen. Las lineas 9-13
    calculan `cambio_7d`, `cambio_30d` e `indice_semanal` con `lag`/ventanas de
    7 y 30 filas ordenadas por `fecha`; si un alimento no tiene precio todos los
    dias, 7 filas no equivalen a 7 dias calendario.

12. El margen de abarrotes no escala con el horizonte y hoy queda en cero por la
    configuracion faltante. `src/api_planes.py` lineas 379 y 429 leen
    `MARGEN_ABARROTE` y lo pasan al solver sin multiplicarlo por `dias / 7`,
    a diferencia del presupuesto, porciones y metas. `Architecture.md` 4/5 lo
    describe como margen fijo prorrateado fuera del solver; el ADR de presupuesto
    escalable y las reglas de horizonte usan `days/7`. Ademas, mientras no se
    complete el bloqueante 1, el valor por defecto es 0 y la canasta no incluye
    abarrotes.

13. Una ranura sin candidatos no vuelve infeasible el plan. `src/solver.py`
    lineas 49-62 separan las ranuras sin candidatos disponibles y las devuelven
    aparte; `src/api_planes.py` lineas 423-424 y 450 las agregan al campo
    `ranuras_sin_candidatos`, pero el solver se ejecuta sin esa ranura y puede
    devolver un plan factible. `AGENTS.md` (Testing Requirements) y
    `Architecture.md` (bloque de ranuras) exigen que una ranura sin candidatos
    reporte infeasible nombrando la ranura. El test
    `tests/test_ranuras.py::test_ranura_sin_candidatos_disponibles` solo prueba
    la separacion, no el estado infeasible.

14. El descarte de embarazo, lactancia y condiciones medicas depende de que el
    LLM rellene los campos. `src/validador_trigger.py` lineas 49-55 solo declina
    si el trigger trae `embarazo`, `lactancia` o `condiciones_medicas`. El
    prompt de `src/chat_intake.py` ya pide esos campos, pero no hay una
    verificacion determinista del mensaje del usuario ni del trigger crudo para
    detectar esos casos si el modelo omite el campo. Un mensaje que incluya una
    palabra de dieta (por ejemplo "dieta" o "alimento") pasa la lista blanca de
    `src/guardrails.py` lineas 30-45 y llega al modelo; si el modelo no marca la
    condicion, el validador no la detecta y el trigger llega al solver. La regla
    de alcance de `Architecture.md` 6.3 exige que el validador determinista
    haga el descarte, no solo que el modelo lo proponga.

15. La documentacion de `contexto_plan` y otras reglas no coincide con el codigo.
    `AGENTS.md` linea 57 ubica `contexto_plan` como campo opcional de
    `POST /planes`; `src/api_planes.py` no lee `contexto_plan`, mientras
    `src/chat_intake.py` linea 190 lo lee en `POST /conversacion`. Ademas
    `Architecture.md` 8 y la tabla de decisiones de `AGENTS.md` prohiben metricas
    personalizadas y dashboards de CloudWatch, pero `infra/observability.tf`
    crea un metric filter y una alarma de CloudWatch; el ADR de
    `Architecture.md` lo registra como excepcion, pero `AGENTS.md` sigue
    prohibiendolo. Por ultimo, `Architecture.md` 3.4 y `AGENTS.md` dicen que el
    mantenimiento de Iceberg se programa periodicamente, mientras el ADR
    "Manual Iceberg bootstrap documented" y `sql/mantenimiento_iceberg.sql`
    dejan `OPTIMIZE`/`VACUUM` como ejecucion manual de runbook sin schedule en
    Terraform.

16. No existen pruebas end-to-end y hay huecos en la cobertura exigida.
    `frontend/package.json` solo define `dev` y `build`; no hay script de tests
    ni pruebas E2E en el repositorio, aunque el criterio de avance de F4 en
    `AGENTS.md` es "end-to-end tests pass" y `docs/despliegue_f0.md` lo declara
    pendiente. En Python no hay tests de las alertas de scraper
    (`publicar_alerta`, `sin_resultados`, `esquema_inesperado` de VTEX) pese a
    la Testing Requirement de scraper; `tests/test_build_zips.py` no cubre
    dependencias de terceros; y `tests/test_validador_trigger.py` define dos veces
    `test_presupuesto_no_numerico_rechaza` (lineas 142 y 203), de modo que el
    primer metodo queda sobrescrito y una prueba no se ejecuta.

## 3. Medios

17. La API devuelve 500 ante cuerpos malformados. `src/api_planes.py` linea 341
    y `src/chat_intake.py` linea 151 hacen `json.loads(evento.get("body") or
    "{}")` sin capturar `JSONDecodeError`; un cuerpo con JSON invalido o un
    cuerpo que no sea un objeto provoca excepcion no controlada en vez de 400.
    `src/validador_trigger.py` linea 174 hace
    `(cuerpo.get("objetivo") or {}).get("tipo", "min_costo")`; si `objetivo`
    llega como cadena o lista, lanza `AttributeError` antes de validar. La API
    no tiene una capa de validacion de esquema HTTP separada del validador de
    trigger.

18. El test de edad de datos depende de la zona horaria local. `src/api_planes.py`
    lineas 31-32 y 319 calculan `edad_datos_dias` con `hoy_utc()` (fecha UTC),
    mientras `tests/test_precios.py` lineas 59-61 compara contra
    `date.today()` (fecha local). En Lima de noche, cuando en UTC ya es el dia
    siguiente, el test falla (`3 != 2`) aunque el codigo sea coherente con la
    convencion UTC de `Architecture.md`. En CI con runner UTC pasa; en
    desarrollo local el resultado depende de la hora.

19. La clave de cache usa un `version_precios` que envia el cliente y que no es
    la fecha de ingesta. `src/api_planes.py` linea 355 toma
    `version_precios = cuerpo.get("version_precios") or fecha_hoy` y lo incluye
    en la clave (lineas 383-388) sin validarlo; `GET /precios` devuelve
    `version_datos` como la fecha del precio (lineas 315-316), no la fecha de
    ingesta. La clave incluye ademas `version_ingesta` desde `META#version`
    (server-side), por lo que variar el valor enviado por el cliente solo crea
    entradas de cache adicionales y consume cupo diario; no hay control de
    servidor sobre `version_precios`. `Architecture.md` 6.9 pide la version de
    precios basada en la fecha de ingesta.

20. El dashboard escanea la tabla completa en cada carga. `src/api_planes.py`
    lineas 268-286 (`_escanear`) ejecuta `scan` con
    `FilterExpression` de tres `begins_with` sobre todo el serving table; DynamoDB
    cobra lectura de todos los items antes de filtrar y el coste crece con
    `HIST#` (hasta 365 dias x 72 alimentos) y con `CACHE#`. No es una discrepancia
    funcional pero es un riesgo de costo y latencia conforme crece el historico;
    no hay proyeccion ni consulta paginada por tabla de alimentos.

21. La reconstruccion de Gold no es atomica y las tareas de Athena no reintentan.
    `sql/gold_limpieza.sql` hace `DELETE FROM gold_metricas_diarias` en una
    query separada y `sql/gold.sql` inserta despues en otra; si el `INSERT`
    falla, Gold queda vacio y el dashboard y la carga quedan sin datos hasta la
    siguiente corrida. En `infra/stepfunctions.asl.json` las tareas de Athena
    (`RepararStagingPrecios` hasta `ConsultarGold`) tienen `Catch` pero no
    `Retry`, aunque `Architecture.md` 2 describe Step Functions con reintentos e
    integracion nativa de Athena.

22. El bootstrap de Iceberg y la carga del catalogo son manuales, y la
    infraestructura no inyecta el bucket de staging en el DDL. `sql/staging_ddl.sql`
    lineas 23 y 37 contienen `REEMPLAZAR-BUCKET-STAGING`; el reemplazo es un paso
    manual del runbook y no se parametriza por ambiente en Terraform. El
    catalogo `NUTRI#` se carga invocando manualmente `catalogo-loader` (runbook
    paso 3b) y no forma parte de Step Functions; hasta hacerlo, `GET /precios`
    devuelve `grupo` nulo en el dashboard. El ADR de bootstrap manual reconoce
    parte de esto, pero el criterio F2 de "pipeline runs unattended" queda
    condicionado a pasos fuera del estado automatico.

23. `MARGEN_ABARROTE` define un techo de costo fuera del solver, pero el
    validador de menu no revisa abarrotes contra la canasta ni contra una lista
    cerrada de precios; solo limita su peso a 100 g (`PESO_ABARROTE_MAX = 100` en
    `src/validador_menu.py` linea 4). El margen se presenta en el total, pero el
    costo de los abarrotes no se calcula ni se muestra en el menu.

24. Las alertas de scraper no cuadran con el resumen de fallos. En
    `src/scraper_vtex.py` lineas 116-126, las respuestas sin resultados y con
    esquema inesperado publican alerta pero no incrementan `resumen["fallos"]`;
    en `src/scraper_sisap.py` lineas 99-103, "sin resultados" tampoco incrementa
    `fallos`. El resumen final solo alerta si `fallos` es mayor que cero, de modo
    que el estado del handler puede reportar exito sin reflejar los descartes.
    Ademas `publicar_alerta` de VTEX se invoca por cada termino/tienda sin
    agregacion en un lote.

25. La consulta SISAP pide siempre el dia anterior en Lima, tambien en la
    corrida de las 21:00. `src/scraper_sisap.py` linea 60 calcula
    `datetime.now(LIMA).date() - timedelta(days=1)`; la corrida de las 21:00
    vuelve a consultar la fecha de ayer y no la del dia en curso. Si la
    publicacion del boletin sucede antes de esa hora, la corrida de la noche
    queda un dia atrasada; debe verificarse el horario real de publicacion en
    F0. El estado `META#freshness#sisap` se actualiza con la fecha UTC de
    ejecucion (no con `fecha_dato`), por lo que la frescura mostrada puede
    diferir de la fecha del dato mayorista.

26. El filtro de salida del chat no aplica un limite de opciones en todas las
    rutas. `src/guardrails.py` aplica `validar_formato_chat` y luego
    `recortar_respuesta_chat`; el recorte conserva hasta 3 oraciones y hasta 3
    lineas con patron de opcion, pero las opciones incrustadas en una misma
    oracion no se detectan, y si el texto es una sola linea sin puntuacion se
    conserva entera hasta 2000 caracteres. La regla "maximo 3 oraciones y hasta
    3 opciones" queda garantizada solo sobre la estructura que reconoce el
    regex, no sobre el contenido semantico.

27. La validacion de salida del mensaje no revisa el sobre completo ni el
    contenido de `revision` cuando el trigger es invalido; `validar_salida_mensaje`
    (`src/guardrails.py` lineas 203-212) solo mira `respuesta`, URLs, inyeccion y
    longitud. Un trigger invalido se devuelve como `trigger_entregable = None`,
    pero el mensaje del modelo que lo acompanaba puede seguir siendo devuelto si
    paso el validador de salida; el rechazo no obliga a pedir datos al usuario
    con la plantilla fija.

28. La frescura por fuente se calcula con la fecha UTC de la ultima escritura
    valida de Silver, no con la fecha del dato de la fuente; para SISAP el
    `fecha_dato` es el dia consultado en hora Lima y puede ser anterior. En
    `src/silver_lambda.py` lineas 372-384 `registrar_freshness` escribe
    `ahora.date()` y lo expone `listar_precios` como `frescura_por_fuente`. La
    diferencia de calendario entre Lima y UTC puede mostrar datos mas o menos
    frescos que el dato real.

29. El rol `scrapers` comparte permisos amplios. `infra/iam.tf` lineas 44-61,
    68-87 y el rol de `chat`/`planes` en `infra/producto.tf` lineas 100-106 y
    160-166 conceden `logs:CreateLogStream` y `logs:PutLogEvents` sobre
    `arn:aws:logs:*:*:*`; `bedrock:InvokeModel` usa `Resource = ["*"]` en ambos
    roles; `athena:GetQueryResults` en `scrapers` usa `"*"`. No son bloqueantes
    funcionales, pero no cumplen "least-privilege IAM per function" de
    `Architecture.md` 8 ni el ADR de auditoria. `dynamodb_loader` y
    `catalogo_loader` tambien comparten el rol `scrapers` con los scrapers en
    lugar de tener roles propios.

30. `META#presentacion#{sku}` es una clave DynamoDB no documentada. `src/silver_lambda.py`
    lineas 404-427 escribe items con `pk = META#presentacion#{sku}` y TTL de 30
    dias para detectar cambios de presentacion; `AGENTS.md` (DynamoDB Keys) solo
    documenta `PRICE#`, `HIST#`, `NUTRI#`, `META#freshness#`, `CACHE#` y
    `QUOTA#`. Ademas la deteccion de cambio depende de que el SKU vuelva a
    aparecer dentro de la ventana de 30 dias; fuera de ella se pierde el estado
    anterior y no alerta.

31. El comportamiento en AWS de tres piezas no puede verificarse en local y no
    tiene prueba automatica en el repositorio: el build de Amplify con `cd
    frontend` en fases separadas y `baseDirectory = "frontend/out"`
    (`infra/amplify.tf` lineas 20-42), la ubicacion del warehouse Iceberg que
    Athena crea para las tablas sin `LOCATION` (`sql/silver_ddl.sql`,
    `sql/gold_ddl.sql`) frente a los permisos S3 del rol de Step Functions
    (`infra/lakehouse.tf` lineas 137-151), y el acceso en vivo a
    `deepseek.v3.2` con Guardrails y a los modelos de Bedrock. Quedan como
    verificaciones F0 obligatorias, no como hechos comprobados.

## 4. Menores, legado y documentacion

32. `src/diario.py` esta roto: importa `src.ingesta` y `src.sisap` (lineas 1-8),
    modulos eliminados en el PR #32. Ejecutar o importar `src.diario` lanza
    `ImportError`. Es un resto de la etapa local anterior a la arquitectura AWS.

33. `dist/optimizador.zip` sigue existiendo en el directorio local de `dist/`
    aunque el build actual (`scripts/build_zips.py`) no lo genera; el ADR dice
    que el optimizador legacy fue eliminado. `dist/` esta ignorado por git, pero
    el artefacto puede confundir el empaquetado local.

34. `docs/bitacora.md` lineas 113-124 tiene caracteres corrompidos en los
    nombres de rama por escapes perdidos (`2/lakehouse`, `3-f4/producto`,
    `ix/integracion-servidor`, `1/datos-referencia`, `4/dashboard`,
    `2/cambios-gold`, `1/verificacion-real`, `1/micronutrientes-edad`,
    `recha_mayorista_min`). El historial es legible con esfuerzo, pero el
    documento no es fiel al texto original.

35. `Architecture.md` seccion 9 linea 230 conserva la nota "The legacy
    household-of-4 test remains only as regression; the solver operates at
    person level", aunque el test existe (`tests/test_solver.py::test_hogar_de_4`)
    y el solver ya opera a nivel persona; la redaccion de la nota puede leerse
    como pendiente de migracion. Es una desactualizacion documental.

36. La tabla de pruebas de `AGENTS.md` no distingue entre pruebas unitarias
    existentes y gates externos: el smoke test anti-inyeccion contra Bedrock en
    vivo y las pruebas E2E del frontend figuran como requisitos, pero solo la
    parte determinista esta en `tests/test_guardrails.py`; las pruebas de
    interfaz no existen y las de guardrail en vivo quedan para F0.

37. El formulario avanzado del frontend obliga a un presupuesto mayor a 0
    (`frontend/components/MosaicoObjetivos.tsx` lineas 198-201) incluso para
    `min_costo` y objetivos `min_*`, donde `Architecture.md` 5 permite
    presupuesto opcional. El mosaico usa un perfil inicial fijo (30 anos, 70 kg,
    170 cm, moderado, S/ 150) para los atajos; la UI lo advierte, pero el atajo
    no permite editar el perfil sin pasar por el formulario avanzado.

38. La ranura `lacteos_huevos` incluye `Leche evaporada` entre sus candidatos,
    pero ese alimento queda excluido por `composicion incompleta` en
    `src/api_planes.py` lineas 90-94 y en `tests/test_real_catalogo.py`, igual
    que `Espinaca`, `Pescado bonito` y `Huevos`. `Architecture.md` 4 documenta
    los cuatro incompletos, pero `Architecture.md` 5 presenta los candidatos
    cargados como filas CENAN completas; la ranura efectivamente dispone de
    menos candidatos que los listados en `data/grupos_intercambio.json`.

39. `src/catalogo.py` aun declara `NOMBRES_TIENDAS = ("plazavea", "wong",
    "metro", "vivanda")` aunque `docs/bitacora.md` y la configuracion por
    defecto excluyen Vivanda por `robots.txt` y `Architecture.md` 3.1 solo
    incluye cadenas VTEX verificadas. No afecta la ejecucion porque la lista
    activa viene de `INGESTA_TIENDAS`, pero mantiene una tienda no verificada en
    el codigo.

## 5. Verificado sin problema

- Suite local: `python -m pytest -q` da `244 passed, 1 failed` y `python -m
  unittest discover tests` coincide; el unico fallo es el test de edad de datos
  con fecha local/UTC del punto 18.
- `terraform -chdir=infra validate` devuelve Success; `terraform -chdir=infra
  fmt -check -recursive` no reporta diferencias. La ausencia de claves en los
  tfvars no la detecta `validate`; se verifico leyendo los archivos y la
  expresion de `infra/producto.tf`.
- Tamano de paquetes: `planes.zip` 98.4 MB sin comprimir y `silver.zip` 172.4 MB
  sin comprimir, ambos bajo el limite de 250 MB; `scraper_vtex.zip` y
  `scraper_sisap.zip` 3.9 MB; `catalogo_loader.zip` 0.1 MB; `dynamodb_loader.zip`
  casi vacio. `chat.zip` pesa 0.2 MB y es el paquete con la dependencia faltante
  del punto 2.
- Consistencia de datos: 72 alimentos en `data/catalogo_nutricional.json`, 9
  grupos, 92 filas de requerimientos con 22 grupos etarios (88 filas de
  micronutrientes mas 4 filas de macros), 8 ranuras en
  `data/grupos_intercambio.json`, 61 candidatos unicos, todos los candidatos
  existen en el catalogo y tienen termino de busqueda en `src/catalogo.py`;
  116 recetas en `data/recetario.json` y todos sus ingredientes existen en el
  catalogo; 24 alimentos con desperdicio distinto de cero; 29 filas en
  `sql/mapeo_mayorista.sql`; los cuatro alimentos con composicion incompleta
  coinciden con `tests/test_real_catalogo.py`.
- Capa determinista: `src/guardrails.py` normaliza invisibles y homoglifos,
  aplica patrones de inyeccion, lista blanca de tema con limites de palabra,
  limite de 1000 caracteres y estado de 10 mensajes; las pruebas de
  `tests/test_guardrails.py` cubren inyecciones, base64, falsos positivos,
  contexto del plan y formato de respuesta.
- Trigger y solver: `src/validador_trigger.py` rechaza esquemas y enums
  invalidos, rangos fisiológicos, embarazo/lactancia/condiciones cuando vienen
  en el trigger, metas duplicadas, bases no validas y presupuesto negativo;
  aplica clamps de proteina, kcal, grasa, carbohidrato y limites superiores;
  `tests/test_validador_trigger.py`, `tests/test_requerimientos.py`,
  `tests/test_objetivos.py`, `tests/test_solver.py`, `tests/test_mga.py` y
  `tests/test_ranuras.py` pasan en lo que no toca los hallazgos anteriores.
- Cache y API: la clave de cache agrupa por bucket, normaliza alergias y tildes,
  incluye objetivo, metas, dias, ranuras, margen, perfil, pisos, techos,
  `version_ingesta` y filtra `expires_at`; `solo_revision` no consume cupo;
  la renarracion de alternativa si consume cupo (prueba
  `test_renarrar_consume_cuota`); los endpoints `/precios`, `/historia` y
  `/planes` tienen validacion basica de parametros y paginacion de DynamoDB.
- Privacidad: no se imprimen cuerpos de request ni transcripciones; el chat no
  persiste estado; la cache no guarda la persona ni requerimientos en claro
  (solo `nota_hash` de 12 hex de la nota de redaccion, que es una preferencia
  libre); `QUOTA#` solo guarda contador y TTL; los logs de guardrail no incluyen
  contenido.
- Infraestructura: buckets con bloqueo publico y cifrado, objeto
  `recetario.json` subido por Terraform, workgroup Athena con limite de escaneo
  de 100 MB, tabla DynamoDB on-demand con TTL, dos schedules EventBridge con
  cron UTC correcto (`cron(0 10 * * ? *)` y `cron(0 2 * * ? *)`), regla de
  fallos de Step Functions hacia SNS, Budget de 10 USD, retencion de logs de
  14 dias, guardrail con temas denegados y politica de prompt attack, permisos
  `ApplyGuardrail`/`GetGuardrail` en chat y planes, roles con permisos de
  lectura de Bronze/staging y escritura de staging/DynamoDB para Silver y
  loader, y `MSCK REPAIR TABLE` en el estado de staging.
- Pipeline SQL: Silver y staging comparten layout Hive
  `year=/month=/day=/hour=`, `silver_merge.sql` filtra por fecha UTC y
  `disponible = true`, `gold.sql` excluye precios por litro de la brecha
  mayorista-minorista, `carga_dynamodb.sql` limita a 365 dias y el loader
  pagina resultados de Athena y escribe `PRICE#` solo para la ultima fecha de
  cada alimento mientras escribe `HIST#` para toda la serie.
- Frontend: dashboard con tabla ordenada por variacion semanal absoluta, grafico
  SVG propio, selector Dia/Mes/Anio, aviso de frescura/datos, sustitutos
  baratos por grupo, estado vacio y descargo no medico en el layout;
  planificador chat-first con mosaico de 5 objetivos, formulario avanzado de 8
  objetivos, confirmacion con banda de kcal y metas/clamps, pestanas de
  canasta/menu/alternativas, columna de kcal por alimento, pasos de preparacion
  si el modelo los devuelve y manejo de 429/400/errores de red.
- Pruebas de contrato de infraestructura: `tests/test_infra_contratos.py`
  cubre guardrail con temas denegados y permisos, recetario en S3, reparacion
  de staging, layout de staging, Amplify sin monorepo, CI/CD con validate y
  build, alternativas factibles en frontend, alertas de guardrail a SNS,
  empaquetado de factores de conversion, 22 grupos sin etiquetas huerfanas y
  candidatos y terminos completos del catalogo.

Estado de gates reconocido por `AGENTS.md`: F4 en progreso; siguen pendientes
el despliegue y la validacion de 7 dias en AWS (F0, incluida la verificacion en
vivo de Bedrock Guardrails), la revision del nutricionista (F1), las pruebas
end-to-end (F4), las alertas de Budgets en AWS y la promocion a `prod`. Este
documento no modifica codigo ni infraestructura.

## 6. Estado de correccion (rama `fix/auditoria-qa`)

Los 39 puntos de este documento fueron corregidos en la rama `fix/auditoria-qa`.
Verificacion local tras las correcciones: `pytest` 280 passed, `unittest
discover tests` OK, `terraform -chdir=infra validate` OK, `terraform -chdir=infra
fmt -check -recursive` OK, `npm run build` OK, `scripts/build_zips.py` genero
todos los ZIP por debajo de 250 MB (silver 172.4 MB, planes 98.4 MB, chat 98.3 MB
sin comprimir; chat incluye `pulp` y `highspy`) y el ASL renderizado es JSON
valido con 18 estados.

Correcciones por punto:

1. Se agregaron `MARGEN_ABARROTE`, `QUOTA_DIARIA`, `MGA_K`, `MGA_DELTA` y los
   factores de brecha a `terraform.dev.tfvars`, `terraform.prod.tfvars`,
   `terraform.tfvars.example` y el tfvars local; `infra/producto.tf` usa
   `lookup` con valores por defecto.
2. `scripts/build_zips.py` agrega `DEPENDENCIA_SOLVER` y plataforma arm64 al
   paquete `chat`; `tests/test_build_zips.py` verifica que todo paquete con
   `solver.py` declare `pulp` y `highspy`.
3. `infra/providers.tf` declara backend `s3` parcial; `deploy.yml` pasa
   `-backend-config` con `TF_STATE_BUCKET`, key por ambiente, region y
   `use_lockfile=true`; el runbook documenta el bucket de estado.
4. `ids_excluidos` normaliza tildes y mayusculas en alimentos, grupos, alergias
   y exclusiones; pruebas nuevas en `tests/test_api_planes.py`.
5. `derivar_pisos_y_techos` agrega el techo de proteina
   (`proteina_meta_g_por_kg_max * peso * dias`); el solver maximiza hasta ese
   techo y `plan` pasa el peso de la persona; prueba en `tests/test_objetivos.py`.
6. `validador_menu` exige gramos de cada alimento de la canasta dentro de la
   tolerancia (piso y techo), costo y nutrientes por arriba y por abajo, pasos
   obligatorios por comida, tope total de abarrotes y deteccion de receta usada
   tambien por tokens del nombre.
7. `plan` y `clave_plan` distinguen `presupuesto = 0.0` de `None`; el solver
   recalcula el costo minimo viable cuando el presupuesto cero es infactible.
8. Los scrapers escriben en Bronze toda respuesta recibida (incluidos estados
   no 200, vacios y esquema inesperado); Silver omite objetos con estado HTTP no
   exitoso y cuerpos VTEX que no son lista.
9. `llamar_bedrock` y `invocar_modelo` registran `guardrail_rechazo` cuando
   Bedrock interviene; se agrego el metric filter del log group `planes` hacia
   la misma metrica y alarma de SNS.
10. VTEX procesa por lotes de `INGESTA_LOTE` (50 por defecto), aplaza jitter
    tambien en fallos/descartes y corta de forma ordenada si el tiempo restante
    de Lambda es menor a 15 s; dev tfvars usa jitter 2-5 s.
11. `gold.sql` usa `MERGE` idempotente, cambios por fecha calendario con
    intervalos de 7/30 dias y ventana movil por fechas; los factores de brecha
    vienen de configuracion Terraform (`BRECHA_FACTOR_PRESENTACION`,
    `BRECHA_FACTOR_MARGEN`, valor inicial 1.0 pendiente de validacion).
12. El margen de abarrotes se escala por `dias / 7` en `plan`.
13. Una ranura sin candidatos devuelve estado `infactible` nombrando las
    ranuras en `mensaje`, `conflicto` y `ranuras_sin_candidatos`, sin ejecutar
    el solver.
14. `guardrails.detectar_fuera_de_alcance` declina deterministicamente antes
    del modelo los mensajes con embarazo, lactancia o condiciones medicas
    comunes; el validador de trigger mantiene el filtro de campos.
15. `AGENTS.md` y `Architecture.md` alinean `contexto_plan` en
    `/conversacion`, la excepcion de metrica de rechazos, la version de precios
    del servidor y el mantenimiento manual de Iceberg.
16. Se agrego `tests/test_e2e_flujo.py` (chat, trigger, solver, narrativa,
    cache y `GET /precios`); tests de scrapers, catalogo loader, interfaz
    determinista, build de zips y prueba duplicada renombrada. La prueba de
    navegador del frontend sigue siendo el gate F4 declarado en `AGENTS.md`.
17. `api_planes` y `chat_intake` devuelven 400 ante cuerpo JSON invalido o no
    objeto; `validador_trigger` rechaza `objetivo` no diccionario.
18. `tests/test_precios.py` usa la fecha UTC (`datetime.now(timezone.utc)`)
    para comparar contra `edad_datos_dias`.
19. `plan` ignora el `version_precios` del cliente y deriva la version de
    precios del servidor desde `META#version`; el frontend dejo de enviarlo;
    pruebas de clave y endpoint.
20. `listar_precios` consulta por alimento con `Query` (catalogo local) y
    frescura por fuente con `Query` de las claves configuradas; ya no hace
    `Scan` de toda la tabla.
21. Gold se actualiza con `MERGE` (sin `DELETE` previo); se elimino
    `gold_limpieza.sql`; las tareas de Athena tienen `Retry` y el `Message` de
    SNS de fallo usa `States.JsonToString`.
22. Step Functions crea las tablas DDL con `CREATE TABLE IF NOT EXISTS`
    (statement unico por archivo), fusiona el mapeo mayorista y ejecuta
    `catalogo_loader` en cada corrida; `staging_ddl` y los DDL Iceberg usan
    placeholders inyectados por Terraform con `templatefile` y `jsonencode`
    para escapar SQL multilinea.
23. El validador suma los abarrotes de todo el menu contra
    `PESO_ABARROTE_MAX`.
24. Los scrapers agregan alertas por corrida, cuentan `descartados` y los
    detalles en el resumen; no alertan por cada termino.
25. SISAP consulta la fecha de hoy en la corrida de la tarde y la de ayer en
    la de la manana; la frescura se registra con la fecha de particion UTC de
    Bronze.
26. El formato de chat cuenta opciones en linea y separa por `;`; `recortar`
    limita opciones y oraciones incluso en linea.
27. Cuando el trigger es invalido o declinado, la respuesta del chat se
    reemplaza por el pedido de datos o el aviso fuera de alcance; el trigger
    declinado no llega al solver.
28. La frescura por fuente usa la fecha de la particion de Bronze
    (`fecha_de_particion`) en lugar de la hora actual de Silver.
29. IAM se separo en roles `scrapers`, `silver`, `dataloader` y
    `catalogo_loader`; se acotaron logs por funcion, `bedrock:InvokeModel` al
    ARN de `deepseek.v3.2` y `athena:GetQueryResults` al workgroup.
30. `META#presentacion#{sku}` y `META#version` se documentan en `AGENTS.md` y
    `Architecture.md`; la presentacion conserva estado sin TTL.
31. Amplify usa subcomandos `(cd frontend && ...)` en ambas fases; los DDL
    tienen `LOCATION` explicito bajo el bucket de resultados; las
    verificaciones en vivo de Bedrock, VTEX y Athena quedan como gates F0.
32. Se elimino `src/diario.py`, que importaba modulos borrados.
33. Se elimino el artefacto local `dist/optimizador.zip`; `build_zips.py`
    regenera los siete ZIP vigentes.
34. Se reconstruyeron las lineas corruptas de `docs/bitacora.md`.
35. `Architecture.md` actualiza la nota del test de hogar de 4.
36. `AGENTS.md` distingue la prueba E2E backend del gate de navegador y la
    verificacion en vivo de Guardrails F0.
37. El formulario avanzado permite presupuesto vacio para `min_costo`,
    `min_carbohidrato` y `min_grasa`; los objetivos de maximizacion lo siguen
    exigiendo.
38. Se quito `Leche evaporada` de la ranura `lacteos_huevos`; queda en el
    catalogo como referencia por composicion incompleta.
39. `src/catalogo.py` ya no lista `vivanda` en `NOMBRES_TIENDAS`.

Hallazgos adicionales corregidos durante la remediacion:

40. `api_planes.plan` no combinaba `data/seguridad_config.json` con la
    configuracion de entorno/SSM, por lo que en AWS faltaban
    `carbohidrato_piso_g_dia`, `grasa_pct_energia_min` y `limites_superiores`;
    ahora mezcla la configuracion nutricional versionada con la del entorno.
41. Los DDL originales tenian dos sentencias `CREATE` en un solo archivo y el
    SQL multinea se interpolaba sin escapar dentro del JSON de Step Functions;
    se dividieron los archivos por sentencia y se usa `jsonencode` en
    `lakehouse.tf`.
42. El mensaje de SNS de `FalloPipeline`/`PublicarFallo` pasaba un objeto
    (`$.error`) en lugar de una cadena; se usa `States.JsonToString`.
43. Los archivos `sql/silver_ddl.sql` y `sql/staging_ddl.sql` combinados se
    reemplazaron por cuatro DDL de una sentencia; el runbook y las pruebas se
    actualizaron.

Pendientes externos que no se pueden ejecutar en local (gates F0/F4 ya
reconocidos): despliegue real en AWS con credenciales, corrida de 7 dias de
VTEX/SISAP, acceso en vivo a `deepseek.v3.2` y Bedrock Guardrails, build real
de Amplify, ejecucion real de Athena sobre Iceberg y prueba de navegador del
frontend. Los valores de factores de brecha (`1.0`) y la configuracion
nutricional propuesta siguen pendientes de validacion de producto/nutricionista.
