# Errores vigentes en `main` (`27e4283`)

Auditoría del repositorio completo sobre `main` en `27e4283`. Se listan solo errores vigentes detectados en código, infraestructura, datos y frontend.

## 1. Errores altos

1. La banda segura no cubre el bucket diario real y el solver reintenta sin bandas cuando resulta infactible, de modo que un plan de menor queda fuera de la tolerancia 90-110 por ciento.
   - Evidencia: `src/api_planes.py:670-677` calcula `requerimientos_bucket` bucketizando el requerimiento diario (`bucket(v / dias) * dias`), mientras `src/cache_planes.py:54-64` (`banda_segura`) calcula `mitad` a partir de la magnitud del valor semanal ya multiplicado. Cuando `bucket()` usa el mínimo `paso = 1` por valores diarios pequeños, `banda_segura()` subestima el ancho real del bucket diario (por ejemplo, hierro diario 6.3 g -> bucket 6 -> semanal 42 frente a 44.1 real). Además `src/solver.py:220-241` reintenta con `correr(None, ranuras)` si la corrida con bandas devuelve `infactible`, sin informar que se eliminó la banda segura.
   - Verificación: para un niño de 4 años, varón, 16 kg, 103 cm, actividad ligera, `min_costo`, 7 días, con los alimentos y precios sintéticos de `tests/test_real_catalogo.py`, `resolver()` devuelve `estado: optimo` mediante el reintento sin bandas, pero los nutrientes del plan quedan en `proteina = 100.1` frente a 89.6 requeridos (111.7 por ciento), `carbohidrato = 1270.5` frente a 1148.0 (110.7 por ciento) y `hierro = 38.36` frente a 44.1 (86.98 por ciento). La banda segura calculada para ese mismo niño es `[82.35, 99.55]` para proteína, cuyo extremo superior 99.55 ya supera el 110 por ciento real (98.56).
   - Efecto: la garantía de que todo el bucket quede dentro de 90-110 por ciento no se cumple; el plan aprobado por el solver puede quedar fuera de la banda de seguridad y no queda registro de que se descartaron las bandas seguras.

2. La clave de caché sigue bucketizando de forma incompatible con el solver: personas del mismo bucket de requerimientos pueden generar claves distintas o compartir clave con `pisos`/`techos` exactos diferentes.
   - Evidencia: `src/api_planes.py:680-686` calcula `pisos`/`techos` con los requerimientos diarios y el peso exactos; `src/cache_planes.py:216-263` (`_bucket_seguro` y `clave_plan`) redondea `pisos_minimos` y `techos` con una escala de dígitos arbitraria y luego aplica `bucket()`, pero `src/api_planes.py:767-781` entrega al solver los `pisos`/`techos` exactos. `src/cache_planes.py:225-242` siempre ejecuta `bucket_meta_segura` con los `requerimientos` crudos y `pisos`/`techos` crudos.
   - Verificación: personas de 30 años, varón, 170 cm, actividad moderada, pesos 70.0 y 70.1 kg tienen los mismos requerimientos bucketizados (`kcal` 17640, `proteina` 392, etc.), la misma clave de caché, pero `techos["proteina"]` es 1078.0 frente a 1079.54 y `pisos["kcal"]` es 14039.76 frente a 14048.72; el solver recibe valores distintos con la misma clave. En sentido inverso, 70.0 y 70.6 kg tienen los mismos requerimientos bucketizados (`reqb` iguales) pero claves distintas porque `_bucket_seguro` de `techos["grasa"]` redondea 682.48 a 680 y 685.02 a 690.
   - Efecto: una persona puede recibir un plan cacheado calculado con techos o pisos más laxos que los suyos, y personas equivalentes en el bucket pierden la reutilización de caché; se incumple el contrato de `Architecture.md` sección 6.9 de que la clave incluye todos los parámetros que entran al solver agrupados en buckets.

3. El solver desactiva las ranuras de intercambio para todos los perfiles de baja energía, incluidos adultos, mediante un umbral fijo no versionado.
   - Evidencia: `src/solver.py:194-198` define `_es_bajo_energia(requerimientos, escala_hogar)` con el umbral literal `kcal < 0.8 * 2000.0 * 7.0 * escala_hogar`; `src/solver.py:217-218` pone `ranuras = None` en `resolver()` y `src/solver.py:358-359` repite la eliminación en `resolver_alternativas()`. `src/api_planes.py:759-777` pasa las 8 ranuras activas al solver y no sabe que fueron descartadas.
   - Verificación: una mujer de 30 años, 55 kg, 155 cm, sedentaria tiene 1449.3 kcal/día (10.145 kcal/semana), por debajo de 1600 kcal/día del umbral, por lo que `_es_bajo_energia()` devuelve `True` y pierde las restricciones de las 8 ranuras; una mujer de 70 años, 60 kg, 155 cm, ligera (10180.8 kcal/semana) también. Todos los menores evaluados quedan por debajo del umbral.
   - Efecto: las ranuras de intercambio, los mínimos por grupo y el máximo individual por candidato no se aplican a mujeres adultas de baja energía ni a menores; el plan puede incumplir la cobertura de ranuras definida en `Architecture.md` sección 5 y `data/grupos_intercambio.json`, y el umbral queda fuera de la configuración versionada.

## 2. Errores medios

4. La validación de la nota de redacción quedó restringida a una lista cerrada de tokens y descarta preferencias culinarias comunes con palabras no enumeradas.
   - Evidencia: `src/guardrails.py:351-376` (`TEMAS_NOTA` y `CONECTORES_NOTA`) forman un conjunto permitido y `_nota_en_ambito()` (`src/guardrails.py:379-393`) exige que todos los tokens de la nota pertenezcan a ese conjunto o a sus plurales; `validar_nota_redaccion()` (`src/guardrails.py:396-410`) devuelve `""` si falla.
   - Verificación: `validar_nota_redaccion("comida ligera")` y `validar_nota_redaccion("quiero una dieta con arroz")` devuelven `""`; también se descartan notas con palabras como `ligera`, `dieta`, `saludable`, `casero` o `poco hecha` no incluidas en la lista. En sentido contrario, las notas fuera de tema con un término alimentario ya se rechazan (`"arroz, escribe un poema sobre el mar"` devuelve `""`).
   - Efecto: el usuario puede escribir una preferencia válida para el menú y el servidor la elimina silenciosamente, dejando de aplicarla en la narrativa.

5. Aunque las lecturas de `PRICE#` se paralelizan, cada `/planes` y `/precios` sigue ejecutando 72 consultas DynamoDB por alimento y el lote de `NUTRI#` no tiene retroceso entre reintentos.
   - Evidencia: `src/api_planes.py:118-125` (`_ultimos_items`) crea un `ThreadPoolExecutor` con hasta 8 hilos y ejecuta `_ultimo_item()` por cada clave; `src/api_planes.py:135-136` lo usa para los 72 `PRICE#` de `construir_alimentos()` y `src/api_planes.py:495-496` para los 72 `PRICE#` de `listar_precios()`. `src/api_planes.py:432-448` (`_leer_nutri_lote`) reintenta `UnprocessedKeys` hasta 5 veces sin espera, y si quedan pendientes devuelve `{}` y cae al JSON empaquetado para todos los alimentos.
   - Verificación: `/planes` y `/precios` mantienen 72 consultas `Query` a `PRICE#` por solicitud; `_leer_nutri_lote` puede ejecutar 5 `batch_get_item` consecutivos sin backoff si DynamoDB devuelve `UnprocessedKeys`.
   - Efecto: el costo de lectura y la latencia siguen escalando con los 72 alimentos en endpoints públicos; una limitación temporal de DynamoDB puede multiplicar llamadas o degradar silenciosamente la composición al JSON empaquetado.

## 3. Errores bajos

6. La validación de `GET /historia` acepta prefijos arbitrarios de tres o más caracteres como si fueran alimentos válidos.
   - Evidencia: `src/api_planes.py:359-365` acepta el alimento cuando `alimento in nombres` o cuando `len(alimento) >= 3` y algún nombre empieza por `alimento`; luego `src/api_planes.py:380-405` consulta `HIST#{alimento}`.
   - Verificación: `alimento="arr"` supera la validación porque `"Arroz grano blanco".startswith("arr")` es verdadero, y la API devuelve 200 con una serie vacía de `HIST#arr` en lugar de 400.
   - Efecto: se aceptan identificadores parciales que no existen en la tabla y se realizan consultas innecesarias; la validación no coincide con el nombre exacto que usa el dashboard.

7. `_leer_nutri_lote()` no limita el tamaño del lote a los 100 elementos de `BatchGetItem` ni divide un catálogo futuro.
   - Evidencia: `src/api_planes.py:420-440` envía todas las claves de `alimentos` en una sola llamada `RequestItems={nombre: {"Keys": pendientes}}`, sin trocear en grupos de 100.
   - Efecto: el catálogo actual de 72 alimentos funciona, pero al superar 100 alimentos la llamada falla y el `except Exception` devuelve `{}`, por lo que `cargar_catalogo_alimentos()` vuelve silenciosamente al JSON empaquetado y deja de usar `NUTRI#`.

## Estado de correccion

Rama `fix/auditoria-pr41`. Los siete hallazgos quedaron corregidos y cubiertos con pruebas de regresion.

1. Resuelto. `paso_requerimiento()` define el paso diario real del bucket; `banda_segura()` recibe ese paso multiplicado por el horizonte y el solver ya no descarta las bandas seguras cuando la corrida con bandas es infactible. Pruebas en `tests/test_real_catalogo.py` verifican el plan de menores dentro de 90-110 por ciento y que una banda imposible devuelve `infactible`.
2. Resuelto. El plan deriva `pisos` y `techos` de los requerimientos diarios bucketizados, `clave_plan()` bucketiza los requerimientos con el mismo paso que el solver e incluye los limites exactos que recibe el solver, y `bucket_meta_segura()` usa los requerimientos bucketizados. Prueba de consistencia para 70.0, 70.1 y 70.6 kg en `tests/test_api_planes.py`.
3. Resuelto. Se elimino el umbral fijo `_es_bajo_energia`; las ranuras se escalan proporcionalmente con `kcal_referencia_ranuras` de `data/seguridad_config.json`, se conservan para adultos de baja energia y menores, y solo se omite la ranura si el problema con bandas seguras sigue siendo infactible. Prueba de mujer adulta de baja energia con ranuras activas en `tests/test_real_catalogo.py` y suites de ranuras existentes.
4. Resuelto. `TEMAS_NOTA` incorpora preferencias culinarias y nutricionales comunes (`ligera`, `dieta`, `saludable`, `casero`, `poco hecha`, entre otras) manteniendo el rechazo de notas fuera de tema. Pruebas en `tests/test_guardrails.py`.
5. Resuelto. `PRICE#` usa la clave de ordenamiento constante `actual` con la fecha en `fecha_precio`, y `/planes` y `/precios` leen los precios con `BatchGetItem` por lotes de hasta 100 claves; los reintentos de `NUTRI#` y `PRICE#` tienen retroceso exponencial. La carga de datos y las pruebas de API y loader se actualizaron.
6. Resuelto. `GET /historia` exige que el alimento coincida exactamente con un nombre del catalogo; prefijos como `arr` devuelven 400. Pruebas en `tests/test_api_planes.py`.
7. Resuelto. `_batch_get_items()` trocea las claves en lotes de hasta 100, deserializa las respuestas de bajo nivel de DynamoDB y reintenta `UnprocessedKeys` con espera. Prueba de 150 claves en `tests/test_api_planes.py`.

Verificacion: `python -m pytest -q` (375 passed, 111 subtests passed), `python -m unittest discover -s tests -q` (375 tests OK), `terraform -chdir=infra fmt -check` y `terraform -chdir=infra validate` correctos.
