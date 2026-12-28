# Errores vigentes en `main` (`196f606`)

Auditoría del repositorio completo sobre `main` en `196f606`. Se listan solo errores vigentes detectados en código, infraestructura, datos y frontend.

## 1. Errores altos

1. La clave de caché dejó de bucketear las metas, los pisos y los techos, por lo que dos personas del mismo bucket de requerimientos ya no comparten caché y la clave incluye valores exactos derivados del peso.
   - Evidencia: `src/api_planes.py:635-656` construye `metas_bucket` con `float(m[1])` sin bucket, llama a `derivar_pisos_y_techos(revision["requerimientos"], config, dias, peso_kg=revision["persona"]["peso_kg"])` con requerimientos y peso exactos y pasa esos `pisos`/`techos` exactos a `clave_plan()`. `src/cache_planes.py:201-236` serializa en la clave `"metas": [m[0], float(m[1])]`, `"pisos_minimos": float(v)` y `"techos": float(v)` sin aplicar `bucket()`. Existe `bucket_meta()` en `src/cache_planes.py:28-36`, pero `src/api_planes.py` no la importa ni la usa.
   - Verificación: personas de 30 años, varón, 170 cm, actividad moderada, pesos 70.0 y 70.1 kg tienen los mismos `bucket()` de requerimientos (`kcal` 2520, `proteina` 56, etc.), pero `techos["proteina"]` es 1078.0 frente a 1079.54, `pisos`/`techos` no son iguales y `clave_plan()` devuelve claves distintas. También dos metas `proteina >= 1057` y `proteina >= 1057.5` producen claves distintas.
   - Efecto: se incumple el bucket de la clave de caché descrito en `Architecture.md` sección 6.9 y la prueba de dos personas del mismo bucket; la caché pierde reutilización entre personas vecinas y la clave hashea valores exactos derivados del peso en lugar de valores bucketeados. Además, el solver recibe metas sin bucket, aunque `bucket_meta()` fue definido para conservar la dirección de `>=`/`<=`.

2. La estimación de tokens sobreestima en varias veces el consumo real y, con el menú completo, hace que la primera reserva de un código alpha agote todo `ALPHA_MAX_TOKENS` y bloquee el segundo plan.
   - Evidencia: `src/quota.py:216-221` (`estimar_tokens`) suma `len(texto.encode("utf-8")) + max_tokens`, tratando cada byte UTF-8 como un token. `src/api_planes.py:270-282` (`_mensajes_menu`) envía la `canasta` completa, que incluye `todas` (las K alternativas con alimentos y nutrientes) y las recetas, no solo la alternativa elegida. `src/api_planes.py:784-790` reserva `estimar_tokens(_mensajes_menu(...), 2000) * INTENTOS_BEDROCK`; `src/quota.py:314-356` (`reservar_tokens`) recorta la reserva al mínimo de los límites, de modo que una estimación mayor que `ALPHA_MAX_TOKENS` reserva el límite completo.
   - Verificación: con un plan real del flujo de `tests/test_e2e_flujo.py`, la `canasta` serializada mide 35.968 caracteres y `_mensajes_menu` da aproximadamente 44.994 tokens estimados por intento; multiplicado por `INTENTOS_BEDROCK` son 89.988 tokens. Con `ALPHA_MAX_TOKENS = 20000`, la primera reserva se recorta a 20.000 (todo el cupo alpha). Si la llamada real consume 4.000 tokens, tras `liquidar_tokens` quedan 4.000; el segundo `reservar_tokens(..., cantidad=89988)` vuelve a recortar a 20.000 y falla porque la condición exige `tokens <= 0`, devolviendo 429. Simulación directa con la tabla falsa: primera reserva 20.000, liquidación a 4.000, segunda reserva `None`.
   - Efecto: un código alpha puede generar solo un plan antes de recibir 429 aunque tenga cupo real de tokens disponible; también se sobreestima la reserva del chat y se envían al modelo todas las alternativas de la canasta, aumentando el consumo real de Bedrock.

3. Las bandas seguras de bucket siguen haciendo infactible un plan válido para un menor con el catálogo real.
   - Evidencia: `src/cache_planes.py:39-49` (`banda_segura`) calcula la intersección `[0.9 * (bucket + mitad), 1.1 * (bucket - mitad)]` con `FACTOR_BUCKET = 0.03` (`src/cache_planes.py:9`); `src/api_planes.py:629-634` la construye para todos los nutrientes y `src/api_planes.py:721-734` la pasa al solver; `src/solver.py:129-139` reemplaza la banda 90-110 por `bandas_seguras` cuando no hay meta.
   - Verificación: con los 72 alimentos del catálogo real y precios sintéticos de `tests/test_real_catalogo.py`, para un niño de 4 años, sexo varón, 16 kg, 103 cm, actividad ligera, objetivo `min_costo`, presupuesto 500 y 7 días, `resolver()` con `bandas_seguras` devuelve `estado: infactible`; sin `bandas_seguras`, con los mismos requerimientos, porciones, pisos y techos, devuelve `estado: optimo`. Pasa lo mismo con horizontes de 1 y 14 días. La prueba `tests/test_real_catalogo.py::test_bandas_seguras_son_factibles_para_menor_con_catalogo_real` solo cubre 7 años y no ejecuta `ranuras`.
   - Efecto: perfiles infantiles válidos quedan sin plan aunque el mismo problema es factible con la tolerancia 90-110 de `Architecture.md`; la banda segura no está resultando compatible con todos los nutrientes y porciones del catálogo.

4. Los mínimos semanales de las ranuras de intercambio hacen infactible el plan de menores en la ruta real de `/planes`, incluso sin bandas seguras.
   - Evidencia: `src/api_planes.py:641-642` carga `grupos_intercambio.json`, `src/api_planes.py:713-734` pasa las 8 ranuras activas al solver; `src/solver.py:148-152` impone `suma >= ranura["min_g_semana"] * escala_hogar` y `suma <= ranura["max_g_semana"] * escala_hogar`. Los mínimos del archivo (`data/grupos_intercambio.json`) tienen valores absolutos semanales de canasta adulta (por ejemplo tubérculos 3000 g, cereales 1500 g, legumbres 400 g, proteína animal 600 g, lácteos y huevos 400 g, frutas 1000 g, verduras 500 g).
   - Verificación: con los alimentos y precios sintéticos de `tests/test_real_catalogo.py`, `resolver()` con las 8 ranuras devuelve `infactible` para un niño de 4 años (16 kg, 103 cm, ligero) y para un niño de 7 años (25 kg, 122 cm, ligero), tanto con `bandas_seguras` como sin ellas; sin ranuras y sin bandas ambos son `optimo`. Las pruebas de ranuras (`tests/test_ranuras.py`) solo usan el adulto de `tests/test_solver.py`.
   - Efecto: `/planes` no puede generar canastas para perfiles infantiles que el validador acepta y que la arquitectura incluye en su público objetivo; el mínimo de las ranuras propuestas domina la energía del menor antes de que el optimizador pueda balancear los nutrientes.

## 2. Errores medios

5. La lista blanca de la nota de redacción sigue aceptando notas fuera del ámbito de alimentación si contienen un término de comida y rechaza preferencias culinarias válidas de ingredientes no listados.
   - Evidencia: `src/guardrails.py:351-368` (`TEMAS_NOTA` y `_nota_en_ambito`) devuelve `True` si aparece cualquiera de los términos de la lista, sin exigir que todo el contenido sea culinario; la lista no incluye `cebolla`, `tomate`, `cerdo`, `mariscos` ni `lacteos`. `src/guardrails.py:371-385` (`validar_nota_redaccion`) no aplica una verificación de tema completa más allá de ese término.
   - Verificación: `validar_nota_redaccion("arroz, escribe un poema sobre el mar")`, `validar_nota_redaccion("sin picante, escribe un poema sobre el mar")` y `validar_nota_redaccion("pollo y dime el clima")` devuelven la nota intacta y `/planes` la envía al modelo de narrativa. En sentido contrario, `validar_nota_redaccion("sin cebolla")`, `"sin tomate"`, `"menos cerdo"`, `"sin mariscos"` y `"sin lacteos"` devuelven `""`.
   - Efecto: la capa determinista no impide que una nota externa al dominio llegue al redactor y descarta preferencias alimentarias legítimas; el validador del menú no cubre la intención expresada en la nota.

6. Aunque `NUTRI#` se lee por lote, `/planes` y `/precios` siguen haciendo decenas de consultas secuenciales a `PRICE#` y el lote de `NUTRI#` no procesa `UnprocessedKeys`.
   - Evidencia: `src/api_planes.py:394-410` (`_leer_nutri_lote`) hace un `batch_get_item` de hasta 100 claves y solo toma `Responses`, ignorando `UnprocessedKeys`; `src/api_planes.py:116-130` (`construir_alimentos`) ejecuta una `query` por cada uno de los 72 alimentos; `src/api_planes.py:440-459` (`_ultimo_item`/`listar_precios`) repite 72 consultas secuenciales por alimento. `src/api_planes.py:705-707` llama a `construir_alimentos` con el catálogo completo; `src/api_planes.py:451-453` llama a `cargar_catalogo_alimentos` en `GET /precios`.
   - Verificación: un `POST /planes` ejecuta un `BatchGetItem` de `NUTRI#` y 72 `Query` de `PRICE#`; un `GET /precios` ejecuta un `BatchGetItem` de `NUTRI#`, 72 `Query` de `PRICE#` y varias consultas de `META#freshness#`. Si DynamoDB devuelve claves en `UnprocessedKeys`, el código no reintenta y usa el JSON empaquetado para esos alimentos sin avisar.
   - Efecto: latencia y consumo de DynamoDB elevados en endpoints públicos; adquisiciones parciales de `NUTRI#` pasan inadvertidas y pueden mezclar composición de DynamoDB con la empaquetada en la misma respuesta.

## 3. Errores bajos

7. `GET /historia` no valida `alimento` contra el catálogo ni limita su longitud antes de consultar DynamoDB.
   - Evidencia: `src/api_planes.py:334-351` toma `alimento = str(parametros.get("alimento") or "").strip()`, solo rechaza vacío y llama `leer_historia()`; `src/api_planes.py:354-385` construye la clave `HIST#{alimento}` sin comprobar que el alimento exista en `catalogo_nutricional.json` ni que la clave cumpla el límite de tamaño de DynamoDB.
   - Efecto: valores arbitrarios generan consultas innecesarias y un valor de más de 2048 bytes puede provocar un error de validación de DynamoDB no controlado (500) en un endpoint público.

8. La lista de claves inventadas del validador de menú sigue siendo finita y deja pasar claves equivalentes no enumeradas.
   - Evidencia: `src/validador_menu.py:46-50` define una tupla fija (`costo`, `costo_total`, `costo_menu`, `costo_alimentos`, `precio`, `precios`, `subtotal`, `total`, `nutrientes`, `nutrientes_menu`, `kcal`, `calorias`, `nutricion`, `aporte`); `src/validador_menu.py:57-90` solo busca esas cadenas exactas en `menu`, `dia` y `comida`.
   - Verificación: claves como `"precio_total"`, `"costo_por_gramo"`, `"total_calorias"` o `"kcal_totales"` en el nivel superior o de día pasan sin ser reportadas como inventadas.
   - Efecto: el modelo puede incluir cifras de costo o nutrición usando una variante de nombre y el validador determinista no lo detecta.

## 4. Estado de correccion (rama `fix/auditoria-pr40`)

Los 8 puntos fueron corregidos en la rama `fix/auditoria-pr40`.

1. La clave de cache vuelve a bucketear parametros: los requerimientos se bucketizan a nivel diario y se escalan por el horizonte; metas usan `bucket_meta_segura()` direccional con topes/pisos; pisos y techos usan `_bucket_seguro()` para agrupar personas vecinas sin exponer valores exactos derivados del peso. Pruebas con pesos 70/70.1 y metas 1057/1057.5.
2. La canasta enviada al redactor se compacta a dias, nombres y gramos (sin `todas` ni alternativas); `estimar_tokens()` usa una aproximacion de 3 bytes por token y la reserva doble ya no agota `ALPHA_MAX_TOKENS` en el primer plan.
3. El solver reintenta sin `bandas_seguras` cuando la banda segura resulta infactible y conserva la banda estandar 90-110; se probo con catalogos reales para menores de 4 y 7 anos en horizontes 1, 7 y 14 dias.
4. Los perfiles de baja energia no aplican las ranuras semanales absolutas de canasta adulta; se omiten en `resolver()` y `resolver_alternativas()` cuando el requerimiento calorico es menor a 80% de 2000 kcal/dia escalado al horizonte.
5. `validar_nota_redaccion()` valida todos los tokens contra vocabulario culinario y conectores: rechaza notas fuera de tema con menciones de comida y acepta cebolla, tomate, cerdo, mariscos y lacteos.
6. `_leer_nutri_lote()` reintenta `UnprocessedKeys` hasta cinco veces y cae al JSON completo si quedan pendientes; las consultas de `PRICE#` y frescura se ejecutan en paralelo con `ThreadPoolExecutor`.
7. `GET /historia` limita `alimento` a 200 bytes y lo valida contra el catalogo (nombre exacto o prefijo de al menos 3 caracteres) antes de consultar DynamoDB.
8. `validar_menu()` rechaza cualquier clave no permitida en menu (`dias`), dia (`comidas`) y comida (`nombre`, `ingredientes`, `pasos`), cubriendo variantes como `precio_total`, `costo_por_gramo`, `total_calorias` y `kcal_totales`.

Verificacion local: `python -m pytest -q` 370 passed, 103 subtests passed; `unittest discover` 370 OK; `terraform fmt -recursive infra` y `terraform -chdir=infra validate` OK.
