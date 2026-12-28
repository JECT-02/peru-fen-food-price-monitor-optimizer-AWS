# Errores vigentes en `main` (`837560f`)

Auditoría del repositorio completo sobre `main` en `837560f`. Se listan solo errores vigentes detectados en código, infraestructura, datos y frontend.

## 1. Errores altos

1. Las bandas seguras siguen haciendo infactible el plan de varios perfiles infantiles válidos en la ruta real de `/planes`.
   - Evidencia: `src/api_planes.py:727-741` calcula `requerimientos_dia_bucket`, `pasos_bucket` y `bandas_seguras` con `bucket_requerimiento()` y `banda_segura(..., pasos_bucket)`; `src/api_planes.py:744-745` deriva pisos y techos desde `requerimientos_dia_bucket`; `src/api_planes.py:830-843` entrega `bandas_seguras`, `pisos` y `techos` al solver. `src/solver.py:262-265` solo reintenta sin ranuras si el problema con bandas y ranuras es infactible, pero no elimina ni relaja las bandas seguras.
   - Verificación: con los 72 alimentos del catálogo real y precios sintéticos de `tests/test_real_catalogo.py`, `resolver()` con las bandas seguras, pisos/techos y ranuras escaladas devuelve `estado: infactible` para: niño de 4 años, varón, 16 kg, 103 cm, ligero; niño de 3 años, varón, 12.5 kg, 1154 kcal/día; niña de 4 años, 15 kg, 1197.8 kcal/día; y niña de 5 años, 17.5 kg, 1317.2 kcal/día. Para el niño de 4 años, sin bandas seguras el mismo problema con los mismos pisos, techos, ranuras y presupuesto devuelve `estado: optimo`. La prueba `tests/test_real_catalogo.py::test_bandas_seguras_y_ranuras_son_factibles_para_menores` solo cubre perfiles de 5 y 7 años con pesos/estaturas concretos y no cubre estos casos.
   - Efecto: `/planes` no puede generar una canasta para varios niños que el validador acepta y que `Architecture.md` incluye en su público objetivo; el usuario recibe un conflicto infactible aunque exista una canasta válida sin la intersección de bandas seguras.

2. Los techos de seguridad derivados del requerimiento de proteína bucketizado permiten superar el tope configurado de 2.2 g/kg de peso real.
   - Evidencia: `src/api_planes.py:744-745` llama `derivar_pisos_y_techos(requerimientos_dia_bucket, config, dias)` sin pasar el peso real; `src/api_planes.py:102-115` recupera `peso_kg = requerimientos_dia["proteina"] / proteina_basal_g_por_kg` y calcula `techos["proteina"] = peso_kg * 2.2 * dias`. `src/cache_planes.py:43-58` redondea el requerimiento diario de proteína con `paso_requerimiento` (paso de 1 g para valores cercanos a 56 g), por lo que el peso recuperado no es el peso real.
   - Verificación: para un varón de 30 años, 76 kg, 170 cm, moderado, la proteína requerida es 60.8 g/día, `bucket_requerimiento(60.8) == 61.0`, el peso recuperado es 76.25 kg y `techos["proteina"] == 1174.25`, frente al tope real `76 * 2.2 * 7 = 1170.4`. Simulando `/planes` con `objetivo: max_proteina`, el solver devuelve `proteina = 1174.25` (2.2368 g/kg real), por encima del techo de 2.2 g/kg. Para 69.6 kg, `techos["proteina"] == 1078` frente a 1071.84 reales.
   - Efecto: el optimizador puede entregar un plan que supera el límite de seguridad de proteína aprobado en `Architecture.md` sección 4 y `data/seguridad_config.json` (`proteina_meta_g_por_kg_max = 2.2`), y el techo efectivo depende del redondeo del requerimiento.

## 2. Errores medios

3. La lista blanca de la nota de redacción sigue rechazando preferencias culinarias válidas con ingredientes o condimentos que no están enumerados en `TEMAS_NOTA`.
   - Evidencia: `src/guardrails.py:351-366` contiene una lista finita de temas y `src/guardrails.py:379-404` (`_nota_en_ambito` y `validar_nota_redaccion`) exige que todos los tokens de la nota pertenezcan a esa lista o a sus plurales; no incluye `pimienta`, `comino`, `ajo`, `limon`, `palta`, `aji`, `cilantro`, `oregano`, `vinagre`, `canela`, `mostaza`, `caldo` ni `cubitos`, entre otros.
   - Verificación: `validar_nota_redaccion("sin pimienta")`, `"sin comino"`, `"sin ajo"`, `"sin limon"`, `"sin palta"`, `"sin aji"`, `"sin cilantro"`, `"sin oregano"`, `"sin vinagre"`, `"sin canela"`, `"sin mostaza"`, `"sin caldo"` y `"sin cubitos"` devuelven `""`; el usuario pierde la preferencia antes de enviar la nota al redactor. Las notas fuera de tema con un término alimentario ya se rechazan (`"arroz, escribe un poema sobre el mar"` devuelve `""`).
   - Efecto: preferencias de menú comunes y válidas se descartan silenciosamente; el conjunto permitido tendría que cubrir al menos todos los alimentos y condimentos del catálogo o aplicar una validación de tema más general.

4. Si la corrida con ranuras escaladas resulta infactible, el solver reintenta sin ranuras y devuelve el plan sin informar que incumple las ranuras de intercambio.
   - Evidencia: `src/solver.py:262-265` ejecuta `correr(bandas_seguras, ranuras_efectivas)` y, si devuelve `infactible` y había ranuras, ejecuta `correr(bandas_seguras, None)`; no hay bandera en la respuesta ni en el log que indique que se eliminaron las ranuras. `src/api_planes.py:830-843` no recibe esa información.
   - Efecto: un plan devuelto como `optimo` puede no cubrir los mínimos de las ranuras de intercambio ni respetar el máximo individual por candidato, contra `Architecture.md` sección 5 y la definición de las ranuras en `data/grupos_intercambio.json`.

## 3. Errores bajos

5. `_leer_precios_lote()` no recupera ítems faltantes del lote cuando solo una parte de los `PRICE#actual` existe, y deja fuera los ítems heredados con clave de fecha.
   - Evidencia: `src/api_planes.py:177-193` llama `_leer_precios_lote`: si el `batch_get_item` devuelve algunos ítems, `any(resultado.get(clave) for clave in claves)` es verdadero y retorna `[resultado.get(clave) ...]` con `None` para las claves faltantes; solo cae a `_ultimos_items()` cuando no existe ningún ítem del lote. `src/dynamodb_loader.py:50-54` ahora escribe `PRICE#{comida}` con `fecha: "actual"` y `fecha_precio`, pero los ítems antiguos con fecha real en la clave siguen en la tabla.
   - Efecto: durante la transición o si un alimento tiene solo el ítem heredado, ese alimento se trata como sin precio y se excluye de `/planes` y `/precios` en lugar de consultar la fila anterior; además los ítems antiguos de `PRICE#` no tienen TTL ni se limpian.

## Estado de correccion

Rama `fix/auditoria-pr43`. Los cinco hallazgos quedaron corregidos con pruebas de regresion.

1. Resuelto. El requerimiento de carbohidrato cubre la energia restante tras proteina y grasa, de modo que los macros suman el kcal objetivo; las ranuras de intercambio se escalan por energia y, si su minimo supera el requerimiento de proteina, se limitan con `fraccion_proteina_ranuras` (0.25 propuesto) para que los perfiles infantiles de 3, 4, 5 y 7 anos sean factibles con bandas seguras, ranuras y techos. Prueba ampliada en `tests/test_real_catalogo.py` con los cuatro perfiles reportados y verificacion de cobertura de ranuras.
2. Resuelto. `derivar_pisos_y_techos()` recibe la holgura del bucket de proteina y calcula el techo desde el borde inferior, por lo que nunca supera el tope real de 2.2 g/kg; el tope entra en la clave de cache como limite efectivo. Pruebas en `tests/test_api_planes.py` para 76 kg, 70 kg y el plan con techos bucketizados.
3. Resuelto. `_nota_en_ambito()` carga los terminos de todos los alimentos del catalogo versionado y suma condimentos comunes (`pimienta`, `comino`, `ajo`, `limon`, `palta`, `aji`, `cilantro`, `oregano`, `vinagre`, `canela`, `mostaza`, `caldo`, `cubitos`, entre otros). Pruebas en `tests/test_guardrails.py`.
4. Resuelto. `resolver()` ya no reintenta sin ranuras: si la corrida con bandas y ranuras es infactible, devuelve `infactible`. Prueba en `tests/test_ranuras.py` con una ranura imposible.
5. Resuelto. `_leer_precios_lote()` recupera por consulta cada clave faltante del lote (incluidos items heredados con clave de fecha) y el loader elimina los `PRICE#` heredados con fecha en la clave; se agrego el permiso IAM de `Query` y `DeleteItem` al rol del loader. Pruebas en `tests/test_api_planes.py` y `tests/test_dynamodb_loader.py`.
