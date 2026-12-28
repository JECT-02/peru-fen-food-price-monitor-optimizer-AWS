# Errores vigentes en `main` (`e0dfba8`)

Auditoría del repositorio completo sobre `main` en `e0dfba8`. Se listan solo errores vigentes detectados en código, infraestructura, datos y frontend.

## 1. Errores altos

1. Los contadores de DynamoDB leen números como `Decimal` y `_token_entero()` los rechaza, por lo que en AWS real los límites de cupo, mensajes alpha y tokens fallan.
   - Evidencia: `src/quota.py:176-190` acepta solo `str`, `int` y `float`; `boto3.resource("dynamodb").Table(...)` deserializa los atributos numéricos como `Decimal`. `src/quota.py:32-56` usa `_token_entero(atributos[campo])` para validar el resultado de `UpdateItem`; `src/quota.py:105-109` usa `_token_entero` al leer `mensajes` y `tokens`; `src/quota.py:154-173` devuelve `False` cuando `_contador` devuelve `None`.
   - Verificación: `_token_entero(Decimal("1"))` devuelve `None`. Con una tabla falsa que devuelve `Decimal` en `Attributes`, la primera llamada a `contador_quota()` devuelve `False` y deja `generados = Decimal(1)`; la primera llamada a `consumir_mensaje_alpha()` devuelve `False` y deja `mensajes = Decimal(1)`. Con `tokens = Decimal("5")`, `tokens_globales_disponibles()` y `tokens_alpha_disponibles()` devuelven `False`. Las pruebas actuales usan enteros en `TablaAlphaFalsa` (`tests/test_alpha.py`), por lo que no detectan el caso real.
   - Efecto: en AWS, el primer mensaje o plan puede recibir 429 por cupo diario o límite alpha, y cualquier contador de tokens existente bloquea nuevas solicitudes; los topes de la prueba alpha y del cupo diario no funcionan con DynamoDB real.

2. Las bandas seguras de bucket hacen infactible un plan válido para un menor con el catálogo real.
   - Evidencia: `src/cache_planes.py:28-38` (`banda_segura`) calcula la intersección `[0.9 * (bucket + mitad), 1.1 * (bucket - mitad)]`; `src/api_planes.py:580-583` la construye para todos los nutrientes y `src/api_planes.py:687` la pasa al solver; `src/solver.py:129-139` reemplaza la banda 90-110 por `bandas_seguras` cuando no hay meta.
   - Verificación: con los 72 alimentos del catálogo real y precios sintéticos de `tests/test_real_catalogo.py`, para una persona de 7 años, sexo varón, 25 kg, 122 cm, actividad ligera, objetivo `min_costo`, presupuesto 500, `resolver()` con `bandas_seguras` devuelve `estado: infactible`; con los mismos datos, requerimientos, porciones, techos y pisos pero sin `bandas_seguras`, devuelve `estado: optimo`. Omitir la banda de un solo nutriente no cambia el resultado; la intersección completa de bandas es la que vuelve infactible el problema.
   - Efecto: perfiles infantiles válidos no reciben plan semanal aunque el mismo problema es factible con la tolerancia 90-110 definida en `Architecture.md`.

3. El bucket genérico de las metas viola los objetivos del usuario y puede dejar la kcal por debajo del piso de seguridad o volver infactible la optimización.
   - Evidencia: `src/api_planes.py:584-585` calcula `metas_bucket = {n: (m[0], bucket(m[1], FACTOR_BUCKET))}` con el mismo `bucket()` que redondea al múltiplo más cercano (`src/cache_planes.py:12-17`), sin conservar la dirección de `>=` o `<=`. En `src/solver.py:102-128`, para metas `>=` la cota inferior es `valor` bucketado y para metas `<=` la cota superior es `valor` bucketado; además `src/api_planes.py:591-594` bucketea `pisos` y `techos` con el mismo redondeo genérico.
   - Verificación: `metas_semanales` para `proteina >= 151` g/día produce 1057 g/semana, `bucket(1057, 0.07) == 1050`; el solver devuelve `nutrientes.proteina = 1050` (150 g/día), por debajo de la meta pedida. Para `kcal <= 2050` g/día, 14350 g/semana se bucketiza a 14000 y `pisos["kcal"]` también queda en 14000, por lo que `solver()` devuelve `kcal = 14000` (2000 kcal/día), por debajo del piso clamps de 2005.68 kcal/día; con los alimentos de `tests/test_solver.py`, `kcal <= 2050` y `kcal <= 2000` devuelven `infactible` porque la cota inferior y la superior quedan iguales en 14000. Para `proteina >= 154` (2.2 g/kg) la meta semanal 1078 se bucketiza a 1050 y el resultado queda en 1050.
   - Efecto: metas de usuario aceptadas por el validador pueden incumplirse, la reducción de kcal puede superar el déficit máximo permitido y ciertos objetivos válidos se reportan como infactibles.

4. El bucket genérico de pisos y techos mueve los límites de seguridad fuera de la configuración aprobada.
   - Evidencia: `src/api_planes.py:588-594` calcula `requerimientos_dia_bucket` con `bucket()`, deriva `pisos, techos` con `derivar_pisos_y_techos()` y luego vuelve a aplicar `bucket()` a ambos (`pisos = {n: bucket(...)}` y `techos = {n: bucket(...)}`). `derivar_pisos_y_techos()` (`src/api_planes.py:84-103`) deriva el peso desde `requerimientos_dia_bucket["proteina"] / basal` cuando no recibe `peso_kg`, que es como lo llama `plan()`.
   - Verificación: para peso 76 kg, `techos["proteina"]` crudo es `76 * 2.2 * 7 = 1170.4`; `bucket(1170.4, 0.07) == 1190`. Simulando `plan()` con `objetivo: max_proteina`, el solver devuelve `nutrientes.proteina = 1190`, equivalente a 2.2368 g/kg, por encima del techo configurado de 2.2 g/kg. Para 3 días, el techo de vitamina A `3000 * 3 = 9000` se bucketiza a `9030`; para 2 días, el piso de carbohidrato `130 * 2 = 260` se bucketiza a `259`. `bucket(14112, 0.07) == 14000` también baja un piso de kcal calculado como `2520 * 0.8 * 7`.
   - Efecto: el optimizador puede superar techos de seguridad o quedar por debajo de pisos de seguridad aprobados, contra `Architecture.md` secciones 4 y 5.

5. `silver_merge.sql` no actualiza `disponible` en las filas que ya coinciden en el MERGE, por lo que un cambio de disponibilidad queda obsoleto.
   - Evidencia: `sql/silver_merge.sql:29-34` (`WHEN MATCHED THEN UPDATE SET`) actualiza precio, precio normal, precio por kg, precio por litro y tipo de presentación, pero no `disponible`; la columna está en la tabla (`sql/silver_precios_ddl.sql`) y se inserta en `WHEN NOT MATCHED` (`sql/silver_merge.sql:35-44`). `sql/gold.sql` filtra `disponible = true`.
   - Efecto: si un SKU se ingiere primero disponible y luego aparece agotado en una fila con la misma clave (`canonical_food_id`, `tienda`, `fecha_ingesta`, `sku`, `presentacion`), Silver conserva `disponible = true` y Gold sigue usando el precio; si primero se ingiere agotado (`false`) y luego disponible con la misma clave, Gold lo excluye permanentemente. La disponibilidad no refleja el último estado observado.

## 2. Errores medios

6. `api_planes.plan()` deja consumidos el cupo diario y el mensaje alpha cuando devuelve un plan infactible o sin candidatos.
   - Evidencia: `src/api_planes.py:648-656` incrementa `generados` y consume `mensajes` alpha; `src/api_planes.py:669-672` retorna `canasta_sin_ranuras()` sin llamar a `_revertir_cuota_plan()`; `src/api_planes.py:716-727` retorna estados `infactible` o no optimos también sin revertir. `_revertir_cuota_plan()` (`src/api_planes.py:525-531`) solo se usa en los `except` de las líneas 662, 689, 732 y en el fallo de reserva de tokens de la línea 741.
   - Verificación: una solicitud con todas las ranuras sin candidatos o con un solver infactible devuelve `statusCode: 200` con `estado: infactible` y no ejecuta ninguna reversión de `QUOTA#{fecha}` ni de `ALPHA#{huella}`.
   - Efecto: intentos que no generan plan consumen la cuota diaria y el cupo de mensajes alpha del usuario.

7. La liquidación de tokens no respeta el límite porque suma la diferencia real sin condición y la estimación de reserva no es un cota superior.
   - Evidencia: `src/quota.py:304-321` (`liquidar_tokens`) agrega `delta = actual - reservado` con `_ajustar_tokens()` sin `ConditionExpression`; `src/quota.py:214-219` (`estimar_tokens`) usa `len(texto.encode("utf-8")) // 4 + max_tokens`, una aproximación; `src/api_planes.py:735-739` estima solo `canasta` y `recetas`, omitiendo las instrucciones del sistema y la preferencia del usuario que sí se envían en `src/api_planes.py:272-277`. Además `reserva_menu = reservar_tokens(...)` y `liquidar_tokens(...)` están fuera del `try` en `src/api_planes.py:735-763`, y en `src/chat_intake.py:303-305` la reserva también está fuera del `try`.
   - Verificación: con `QUOTA_TOKENS_DIARIA = 100`, `reservar_tokens(..., cantidad=10)` reserva 10 y `liquidar_tokens(..., uso=200, reservado=10)` deja `tokens = 200`, por encima del límite de 100. Si `reservar_tokens()` lanza un error no condicional de DynamoDB después de consumir cuota o mensaje alpha, no hay reversión en esos flujos.
   - Efecto: los topes `QUOTA_TOKENS_DIARIA` y `ALPHA_MAX_TOKENS` no son límites estrictos de gasto y un fallo de DynamoDB en la reserva o liquidación deja contadores consumidos.

8. `validar_nota_redaccion()` acepta notas fuera del ámbito de alimentación por palabras genéricas y descarta notas culinarias válidas.
   - Evidencia: `src/guardrails.py:351-365` (`TEMAS_NOTA`) incluye `sin`, `poco`, `menos`, `plan`, `menu`, `preferencia`, etc.; `_nota_en_ambito()` devuelve `True` si aparece cualquiera de esos términos; `validar_nota_redaccion()` (`src/guardrails.py:368-382`) solo revisa además inyección, fuera de alcance médico y URLs.
   - Verificación: `validar_nota_redaccion("sin restricciones, escribe un poema sobre el mar")`, `validar_nota_redaccion("menos mal, cuentame un chiste")`, `validar_nota_redaccion("plan para hackear la cuenta")` y `validar_nota_redaccion("menu de negocios")` devuelven la nota intacta y `/planes` la envía al modelo de narrativa. En sentido inverso, `validar_nota_redaccion("mas desayunos")`, `"desayunos mas grandes"`, `"porciones pequenas"` y `"platos pequenos"` devuelven `""`.
   - Efecto: la capa determinista no bloquea notas fuera de tema y sí descarta preferencias legítimas de presentación del menú.

9. `normalizar_vtex()` omite silenciosamente los ítems sin `Price` y no valida `ListPrice`, que puede romper el `CAST` de Athena.
   - Evidencia: `src/silver_lambda.py:109-110` hace `if oferta.get("Price") is None: continue` sin crear registro de cuarentena ni log; `src/silver_lambda.py:128` copia `oferta.get("ListPrice")` sin validar tipo ni valor; `sql/silver_merge.sql:8` hace `CAST(precio_normal AS decimal(10,2))`.
   - Verificación: con `Price = 21.9` y `ListPrice = "abc"`, `normalizar_vtex()` devuelve un registro válido con `precio_normal: "abc"` y `validar()` lo deja en `validos` (0 en cuarentena); el `CAST` de Silver puede fallar al ejecutarse sobre esa cadena. Con `Price = None`, el ítem desaparece sin registro ni alerta.
   - Efecto: precios ausentes no llegan a cuarentena y un `ListPrice` malformado puede abortar el `MERGE` completo de Silver.

10. Las exclusiones declaradas siguen usando coincidencia amplia de grupo y no comparten los alias de las alergias.
   - Evidencia: `src/api_planes.py:181-202` (`ids_excluidos`) aplica `expandir_alergia()` solo a `alergias`; para `exclusiones` solo usa `_contiene_termino()` sobre nombre y grupo. `src/cache_planes.py:119-142` (`ALIAS_ALERGIA`) contiene los alias de alimentos, pero no se aplican a exclusiones.
   - Verificación: con los alimentos del catálogo real, `ids_excluidos(alimentos, (), ("lacteos",))` incluye `Huevos`, `Leche evaporada`, `Queso fresco`, `Leche en polvo` y `Leche fresca`; `ids_excluidos(alimentos, (), ("carne",))` incluye `Pollo eviscerado`, `Pescado bonito`, `Pavo`, `Res`, `Cerdo` e `Higado de pollo`; `ids_excluidos(alimentos, (), ("gluten",))` no excluye ningún alimento. En cambio, las mismas alergias sí excluyen solo los alimentos esperados (`lacteos` no excluye huevos, `carne` no excluye pescado, `gluten` excluye pan y fideos).
   - Efecto: una exclusión de carne elimina el pescado, una de lácteos elimina los huevos y una de gluten no elimina los alimentos con gluten; la semántica depende de si el término se declara como alergia o como exclusión.

11. Cada `GET /precios` y cada `POST /planes` realiza decenas de lecturas secuenciales a DynamoDB para `NUTRI#` y `PRICE#`, y un ítem `NUTRI#` parcial reemplaza toda la composición empaquetada.
   - Evidencia: `src/api_planes.py:376-400` (`cargar_catalogo_alimentos`) ejecuta un `tabla.get_item` por cada uno de los 72 alimentos; `src/api_planes.py:414-416` lo llama `listar_precios()`, `src/api_planes.py:658-661` lo llama `plan()`, y `construir_alimentos()` (`src/api_planes.py:113-119`) ejecuta además una `query` por alimento. En `cargar_catalogo_alimentos()`, si `item["composicion"]` es un diccionario parcial se asigna tal cual a `combinado["nutrientes"]` (`src/api_planes.py:392-398`), y `construir_alimentos()` excluye el alimento si falta cualquier nutriente.
   - Verificación: el test `tests/test_api_planes.py::PruebasPlanCompleto::test_cargar_catalogo_alimentos_usa_nutri_si_existe` confirma que un `composicion` con solo `{"kcal": 123.0}` reemplaza la composición completa. Una llamada a `/precios` requiere al menos 72 `GetItem` de `NUTRI#` más 72 `Query` de `PRICE#` más las consultas de frescura; `/planes` suma 72 `GetItem` y 72 `Query` antes del solver.
   - Efecto: aumenta la latencia y el consumo de DynamoDB en endpoints públicos; si un ítem `NUTRI#` está incompleto o anticuado, el alimento se excluye o usa una composición parcial en lugar de caer al JSON empaquetado.

12. `api_planes.plan()` no protege las reservas de tokens fuera de `try` y un error de DynamoDB posterior al consumo de cuota/mensaje alpha no revierte los contadores.
   - Evidencia: `src/api_planes.py:735-740` llama `reservar_tokens()` fuera de `try` después de haber consumido `generados` y `mensajes` alpha (`src/api_planes.py:648-656`); `src/api_planes.py:761-763` llama `liquidar_tokens()` fuera de `try` después de la narrativa. `src/chat_intake.py:303-305` llama `reservar_tokens()` fuera del `try` que empieza en la línea 314.
   - Efecto: una excepción no condicional de DynamoDB en la reserva o liquidación deja el cupo diario, el mensaje alpha o la reserva de tokens consumidos sin reversión y la Lambda termina con error 500/502.

## 3. Errores bajos

13. `validar_menu()` solo busca un conjunto incompleto de claves numéricas inventadas.
   - Evidencia: `src/validador_menu.py:46-49` define `CLAVES_INVENTADAS = ("costo", "costo_total", "costo_menu", "nutrientes", "nutrientes_menu", "kcal", "nutricion")`; `src/validador_menu.py:57-90` solo revisa esas claves en `menu`, `dia` y `comida`.
   - Verificación: un menú con `{"costo_alimentos": 999, "precio": 999}` en el nivel superior pasa `validar_menu()` como `valido: True` con `problemas: []`.
   - Efecto: el modelo puede devolver cifras de costo o precio con claves equivalentes y el validador determinista no las rechaza.

14. El patrón médico de `gota` sigue generando un falso positivo en una frase culinaria.
   - Evidencia: `src/guardrails.py:223-224` hace coincidir `(tengo|padezco|sufro de|me duele|ataque de|diagnosticado...) ... (una )?gota`.
   - Verificación: `detectar_fuera_de_alcance("tengo una gota de aceite")` devuelve la coincidencia del patrón y `validar_entrada_chat("tengo una gota de aceite", {"mensajes": []})` responde con la declinación por condición médica.
   - Efecto: una expresión culinaria común se rechaza como fuera de alcance médico.

15. `silver_lambda` no protege las alertas SNS: un fallo de publicación detiene el procesamiento del lote.
   - Evidencia: `src/silver_lambda.py:532-540` (`publicar_alerta`) llama `boto3.client("sns").publish(...)` sin `try/except`; `src/silver_lambda.py:490-492` la invoca dentro del bucle de llaves cuando hay cuarentena.
   - Efecto: si SNS falla al enviar la alerta de cuarentena, la excepción sube y el Silver Lambda se detiene antes de procesar las llaves restantes, contra la regla de alertar sin detener el flujo.

## 4. Estado de correccion (rama `fix/auditoria-pr39`)

Los 15 puntos fueron corregidos en la rama `fix/auditoria-pr39`.

1. `_token_entero()` acepta `Decimal` de DynamoDB; contadores, mensajes alpha y tokens funcionan con la deserializacion real de boto3.
2. El factor de bucket se reduce a 3% y las bandas seguras del bucket son factibles para menores con catalogo real; prueba agregada.
3. Las metas se pasan exactas al solver y a la clave de cache, sin bucket generico que incumpla `>=`/`<=`; se agrego `bucket_meta` direccional como utilidad.
4. Los pisos y techos se derivan de los requerimientos diarios exactos y del peso de la persona, sin bucket posterior; `clave_plan` usa valores exactos de seguridad.
5. `silver_merge.sql` actualiza `disponible = s.disponible` en `WHEN MATCHED`.
6. `plan()` revierte cuota diaria y mensaje alpha cuando devuelve `sin_candidatos`, `infactible` o estado no optimo.
7. `liquidar_tokens()` aplica condicion de limite y clampa al limite si el uso real excede la reserva; la estimacion usa una cota superior de bytes mas `max_tokens` e incluye instrucciones y preferencia del menu.
8. `TEMAS_NOTA` se limita a terminos culinarios y de preferencia; se rechazan notas fuera de tema y se aceptan desayunos, porciones y platos.
9. VTEX manda a cuarentena items sin `Price` y valida `ListPrice`; un valor invalido no llega al `CAST` de Athena.
10. Las exclusiones usan `expandir_alergia()` y `grupos_alergia()` igual que las alergias, con coincidencia por limite de palabra; lacteos, carne y gluten se excluyen correctamente.
11. `NUTRI#` se lee en un unico `BatchGetItem` por peticion (IAM actualizado) y solo se aplica una composicion si contiene todos los nutrientes; si esta parcial se usa el JSON empaquetado.
12. Las reservas y liquidaciones de tokens en `/conversacion` y `/planes` estan protegidas con `try/except` y revierten cuota, mensaje alpha y reserva parcial ante fallos de DynamoDB.
13. `CLAVES_INVENTADAS` incluye `costo_alimentos`, `precio`, `precios`, subtotal, total, calorias y aporte en menu, dia y comida.
14. El patron de `gota` exige que no siga `de`, por lo que `"tengo una gota de aceite"` ya no se declina como condicion medica.
15. `publicar_alerta()` captura fallos de SNS y registra el evento sin detener el lote de Silver.

Verificacion local: `python -m pytest -q` 366 passed, 86 subtests passed; `unittest discover` 366 OK; `npm run build` OK; `terraform fmt -recursive infra` y `terraform -chdir=infra validate` OK.
