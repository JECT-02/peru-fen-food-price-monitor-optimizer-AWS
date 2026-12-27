# Diferencias entre implementación real y propósito

Alcance: se compara el código, datos e infraestructura presentes en la rama `main` (commit `cd08277`) contra `Architecture.md` y `AGENTS.md`. No se modificó ningún otro archivo. Cada punto indica el archivo o módulo real, lo que exige el propósito y la diferencia observada.

## 1. Bloqueantes técnicos (harían fallar la ejecución)

1. **Variable no definida en scraper VTEX**: en `src/scraper_vtex.py`, `poner_en_bronze()` usa `"source": fuente` pero `fuente` no existe en esa función. El scraper VTEX falla con `NameError` al escribir en Bronze. El propósito exige guardar metadatos `source` en Bronze.

2. **Paquete `planes.zip` incompleto**: `scripts/build_zips.py` no incluye `src/chat_intake.py` en el paquete `planes`, pero `src/api_planes.py` importa `src.chat_intake`. El Lambda `planes` falla al importar. El propósito exige un Lambda de API que ejecute `/planes`.

3. **Paquete `chat.zip` incompleto**: `chat` no incluye `src/solver.py`, pero `chat_intake.py` importa `validador_trigger.py`, y este importa `OBJETIVOS` de `solver.py`. El Lambda `chat` falla al importar. El propósito exige el validador de trigger en el flujo de conversación.

4. **Clave de tabla DynamoDB incompleta**: la tabla `serving` tiene clave primaria compuesta `pk` + `fecha`. `src/cache_planes.py` (`item_cache`) y `src/catalogo_loader.py` escriben ítems sin el campo `fecha`. `put_item` falla con `ValidationException` al guardar caché y catálogo `NUTRI#`. El propósito exige caché de planes y catálogo nutricional en DynamoDB.

5. **IAM insuficiente para Silver**: el Lambda Silver usa el rol `scrapers`, cuyo policy solo permite `s3:PutObject` en Bronze y staging. Silver llama a `list_objects_v2` y `get_object` sobre Bronze. Faltan `s3:GetObject` y `s3:ListBucket`. El propósito exige que Silver lea Bronze.

6. **IAM insuficiente para API y chat**: los roles `planes` y `chat` no tienen permisos `ssm:GetParametersByPath`, pero `cargar_configuracion()` los llama en Lambda si `PARAM_ROOT` existe. `planes` tampoco tiene `dynamodb:Query`, que usa `construir_alimentos()`. El propósito exige configuración por Parameter Store y lectura de precios de DynamoDB.

7. **IAM insuficiente para el cargador DynamoDB**: el rol `scrapers` (usado por `dynamodb_loader`) no tiene `athena:GetQueryResults`, pero `dynamodb_loader.py` lo llama. El propósito exige cargar resultados de Athena a DynamoDB.

8. **IAM insuficiente para Step Functions y Scheduler**: el rol de Step Functions no tiene permisos de S3, Glue ni ejecución de Athena más allá de `athena:StartQueryExecution/GetQueryResults/StopQueryExecution` sobre `*`. Además el Scheduler usa el rol de Step Functions, cuya política de confianza solo acepta `states.amazonaws.com` y no incluye `states:StartExecution`. Los schedules del pipeline no pueden iniciar la ejecución. El propósito exige que EventBridge Scheduler inicie Step Functions y que este ejecute Athena e Iceberg.

9. **Lambdas sin permisos ni recursos Terraform**: `optimizador.zip` y `catalogo_loader.zip` se construyen en `scripts/build_zips.py`, pero no existen recursos `aws_lambda_function`, roles ni permisos para ellos en `infra/`. El propósito exige el optimizador como Lambda ZIP y el catálogo nutricional en `NUTRI#`.

10. **Athena sin límite de escaneo**: `infra/lakehouse.tf` crea el workgroup con `result_configuration`, pero sin `bytes_scanned_cutoff_per_query`. El propósito exige un workgroup dedicado con límite de datos escaneados por consulta.

11. **Falta `package-lock.json` en frontend**: `frontend/` solo tiene `package.json`. El build spec de Amplify ejecuta `npm ci`, que requiere `package-lock.json`. El despliegue del frontend falla. El propósito exige build con `npm ci` + `npm run build`.

12. **CORS con origen sin esquema**: `infra/producto.tf` usa `allow_origins = ["${aws_amplify_app.frontend.default_domain}"]` (dominio sin `https://`). El navegador rechaza el CORS. El propósito exige CORS restringido al origen del frontend (incluye esquema).

## 2. Ingesta y Bronze

13. **Particiones Bronze con hora de Lima, no UTC**: `src/scraper_vtex.py` y `src/scraper_sisap.py` construyen `year/month/day/hour` con `datetime.now(LIMA)`. El propósito fija que todas las fechas del pipeline son UTC. En la corrida de las 21:00 Lima (02:00 UTC del día siguiente), Silver busca la partición del día UTC y no encuentra los objetos.

14. **Jitter por defecto 2-3 s, no 2-5 s**: `.env.example`, `infra/terraform.tfvars.example` y los valores por defecto usan `INGESTA_JITTER_MIN=2` y `INGESTA_JITTER_MAX=3`. El propósito pide jitter de 2 a 5 segundos.

15. **Sin alerta por 0 filas ni cambio de esquema**: los scrapers VTEX y SISAP solo alertan cuando hay fallos HTTP o excepciones. Si la fuente responde 200 con lista vacía o cambia el esquema, no se publica alerta SNS. El plan de pruebas exige alertar cuando una fuente devuelve 0 filas o cambia el esquema.

16. **Sin control de disponibilidad en el optimizador**: el propósito dice que un producto sin stock se marca `available = false` y se excluye. Silver guarda el campo `disponible`, pero `sql/silver_merge.sql`, `sql/gold.sql` y `src/api_planes.py` no filtran `disponible = true`; los precios agotados pueden llegar a Gold y al optimizador.

## 3. Silver, Gold e Iceberg

17. **Silver no normaliza a precio real por kg o L**: el propósito exige que Silver normalice presentaciones (kg/L, granel, bolsa, malla, unidad, paquete) y separe precio regular y promocional. `src/silver_lambda.py` solo guarda `precio_actual`, `precio_normal`, `presentacion` y `disponible` tal como llegan; no usa `src/presentaciones.py` ni calcula precio por kg/L.

18. **Silver no resuelve presentaciones ni alerta cambios de presentación**: el propósito exige reglas explícitas de presentación y alerta cuando cambia la presentación. Silver solo hace resolución de entidad y outliers. No hay alerta de cambio de presentación.

19. **Los outliers usan el lote actual, no ventana móvil temporal**: el propósito pide outlier robusto por producto sobre ventana móvil (IQR o z modificado con MAD). `marcar_atipicos()` calcula IQR sobre el grupo `producto_encontrado` del lote recibido, sin ventana temporal. Se configura `FACTOR_IQR` y `MIN_MUESTRAS_ATIPICO`, pero no hay ventana móvil por fechas.

20. **Silver no publica alertas SNS**: el propósito exige que los registros en cuarentena disparen alerta SNS sin detener el flujo. `src/silver_lambda.py` escribe en `quarantine/` pero no publica en SNS.

21. **Sin mantenimiento de Iceberg**: el propósito exige programar `OPTIMIZE` y `VACUUM` periódicos. No existe schedule ni SQL de mantenimiento en `infra/` ni en `sql/`.

22. **Sin paso de creación de tablas Iceberg/staging/tablas de mapeo en Terraform**: `sql/silver_ddl.sql`, `gold_ddl.sql`, `staging_ddl.sql`, `mapeo_mayorista*.sql` se ejecutan manualmente según `docs/despliegue_f0.md`. El propósito exige infraestructura como código y pipeline desatendido; el despliegue depende de pasos manuales.

23. **Gold no calcula `fuente` del precio**: el propósito dice que `PRICE#` guarda la fuente del precio. `sql/gold.sql` no propaga `fuente`; `src/dynamodb_loader.py` guarda `"fuente": "gold"` por defecto. El dashboard muestra `gold` en lugar de la tienda o cadena de origen.

24. **`GET /precios` no usa `META#freshness` ni separa por fuente**: el propósito define `META#freshness#{fuente}` como fecha de última ingesta exitosa. Silver lo escribe por `vtex-{tienda}` o `sisap-{mercado}`, pero la API no lo lee; calcula la edad con el máximo `fecha` de los ítems `PRICE#`. No hay indicador de frescura por fuente.

## 4. Pipeline y Step Functions

25. **Schedules duplicados**: `infra/scheduler.tf` crea 4 schedules que invocan directamente los scrapers VTEX y SISAP. `infra/lakehouse.tf` crea además 2 schedules que invocan el pipeline de Step Functions a las mismas horas. El propósito define un único disparo a las 05:00 y 21:00 con orquestación Step Functions; con lo real se duplica la ingesta y los schedules directos se saltan Silver/Gold.

26. **Fallo del Map no puede publicar en SNS**: en `infra/stepfunctions.asl.json`, el estado `PublicarFallo` dentro del Map usa `TopicArn.$ = "$.topicos.alertas"`. El input del Map es el ítem `{fuente, funcion}` y no contiene `topicos`. El camino de alerta de fallo del scraper falla por ruta inexistente. El propósito exige alertas de fallo a SNS.

27. **`ProcesarSilver` no recibe llaves explícitas**: el ASL invoca Silver con `Payload: {}`. Silver lista la partición UTC del día. Por el punto 13 (Bronze con fecha Lima), en horarios nocturnos no procesa los objetos correctos. El propósito exige que Silver procese la ingesta del día en UTC.

28. **El Lambda Silver no se empaqueta con `data/seguridad_config.json` ni `data/catalogo_nutricional.json`**: no los necesita para IQR, pero si se espera que use configuración versionada de validación, hoy no hay configuración de umbrales incluida en el ZIP. El propósito pide umbrales configurables; el ZIP solo lee variables de entorno/SSM si existen, sin archivo de configuración.

## 5. DynamoDB, API, caché y cupo

29. **`MARGEN_ABARROTE` no está configurado**: el propósito exige un margen fijo prorrateado por abarrotes fuera del solver. `src/api_planes.py` lee `config.get("MARGEN_ABARROTE", 0)`, y `infra/producto.tf`/`terraform.tfvars.example` no lo definen. En AWS el margen seria 0 por defecto.

30. **Cupo diario no configurable y contabiliza de más**: `src/quota.py` fija `QUOTA_DIARIA = 200` en código, no lo lee de Parameter Store. `plan()` incrementa el cupo antes de validar y antes de consultar caché, así que cuenta solicitudes inválidas y solicitudes servidas desde caché. El propósito dice contar turnos de chat y planes generados; el contador real no distingue ambos tipos.

31. **Caché no distingue la nota de redacción**: si se solicita la misma alternativa ya narrada pero con `nota_redaccion` distinta, `plan()` devuelve el plan cacheado sin re-narrar. El propósito dice que la nota se pasa al rol narrativo para reescribir el menú.

32. **Presupuesto en la clave de caché redondeado en soles absolutos**: `src/cache_planes.py` usa `round(float(presupuesto), 0)` en lugar de bucket porcentual de 5-10 %. El resto de parámetros usa bucket de 7 %. El propósito pide bucket de 5-10 % para el presupuesto también.

33. **Alergias no se agregan en bucket**: el propósito dice que las alergias van agregadas/bucket en la clave de caché. La implementación solo las ordena y las incluye exactas en el JSON que se hashea. No hay bucket de alergias.

34. **`POST /planes` devuelve 400 para max sin presupuesto**: el propósito permite dos salidas: asignar `min_costo` con las metas o pedir presupuesto. Realmente el validador rechaza con `invalido` y no intenta `min_costo`. Es una de las dos opciones, pero no aplica el fallback.

35. **No hay rango de gasto en la salida del solver/API**: el propósito dice que el frontend muestra rango de gasto (mín-máx) desde el JSON del solver. El solver entrega un único `costo_total`; no existe rango.

36. **Datos viejos no exponen su edad en el plan**: el propósito dice que si el precio está viejo se usa el último y se muestra su edad. El plan usa `PRICE#` sin revisar antigüedad y no devuelve `edad_datos`. La edad solo aparece en `GET /precios` de forma global.

37. **No hay log cuando falta precio**: el propósito dice que un alimento sin precio se excluye y se registra. `construir_alimentos()` lo agrega a `excluidos` en la respuesta, pero no escribe log en CloudWatch.

## 6. Optimizador y reglas nutricionales

38. **Perfil `balanceado` fuerza proteína al 100 %, no al 90 %**: `src/api_planes.py` llama a `resolver_alternativas(..., "balanceado", ...)`. En `src/solver.py`, el perfil `balanceado` aplica `proteina_piso = 1.00`. El propósito dice que la banda base de cada nutriente es 90-110 % (y el ADR dice que los perfiles fueron reemplazados por la lista blanca de objetivos). En la práctica `min_costo` exige proteína >= 100 % del requerimiento, no >= 90 %.

39. **Las metas reemplazan la banda 90-110 % completa del nutriente**: en `construir_base()`, si un nutriente está en `metas`, se aplica solo la meta y se omite la banda por defecto. El propósito dice que las metas son restricciones duras que pueden mover un borde, manteniendo la banda base y sin bajar de pisos de seguridad. Realmente una meta baja (por ejemplo `hierro >= 1`) puede dejar el aporte por debajo del 90 % del requerimiento.

40. **Cortes de variedad siguen activos como ruta alternativa**: el propósito/ADR dice que MGA reemplaza los cortes enteros sobre `y_i` y que estos se eliminan al aterrizar MGA. `src/solver.py` mantiene `cortes` en `construir_base`, `resolver` y `resolver_alternativas`, y `src/optimizador_lambda.py` los expone. La API no los usa, pero el código y tests antiguos permanecen.

41. **Lambda optimizador no implementa el contrato nuevo**: `src/optimizador_lambda.py` solo acepta `alimentos`, `requerimientos`, `perfil`, `presupuesto`, `alergias`, `cortes_variedad`, `margen_abarrote` y `escala_hogar`. No acepta `objetivo`, `metas`, `pisos_minimos`, `techos`, ni MGA. El propósito exige lista blanca de objetivos, metas, MGA y validación previa por el validador de trigger.

42. **Alergias no excluyen por grupo**: el propósito dice excluir alergias y exclusiones declaradas por alimento o grupo. `ids_excluidos()` busca alergias solo en el nombre; las exclusiones sí buscan en nombre y grupo.

43. **Estados del solver y narrativa**: el solver devuelve `estado` `optimo`/`alternativa_paso`, pero no asigna un campo de `mensaje` de conflicto si falla por meta; la API agrega un mensaje genérico solo cuando el estado es `infactible`. El propósito pide devolver el conflicto identificado sin narrativa para que el chat pida ajustar; hoy no se identifica la meta en conflicto.

## 7. IA, narrativa, recetas y validadores

44. **Recetario en el paquete del Lambda, no en S3**: el propósito dice que las recetas viven en S3 y la recuperación es filtro por ingredientes sobre datos S3. Realmente `data/recetario.json` se copia dentro del ZIP de `planes` y se lee del disco local. No hay bucket S3 de recetas ni lectura desde S3.

45. **Validador de menú no recalcula costo ni nutrición**: `src/validador_menu.py` solo verifica que los ingredientes existan en la canasta y que la suma de gramos no exceda los gramos de la canasta con 2 % de margen. No recalcula costo ni nutrientes desde las tablas. El propósito exige recalcular costo y nutrición y rechazar si no coinciden.

46. **Validador de menú no revisa estructura ni cifras del modelo**: el validador solo mira `dias[].comidas[].ingredientes`. No verifica `pasos`, número de comidas, ni que el modelo no haya inventado costos o valores nutricionales. El propósito dice que el modelo no puede producir costos, cantidades ni cifras nutricionales propias y que el validador lo controla.

47. **Modelo no puede usar abarrotes de despensa**: el propósito permite ingredientes del solver más abarrotes básicos. El validador rechaza cualquier ingrediente que no esté en la canasta del solver. En la práctica no se permiten aceite/sal/ajo/condimentos fuera de la canasta.

48. **No existe la ruta “no quiero este plato”**: el propósito describe re-proponer otro plato con los mismos ingredientes de la canasta y revisarlo sin correr el solver. La implementación tiene `narrar_alternativa` para cambiar de canasta y `nota_redaccion` como texto de preferencia, pero no una ruta distinguida de re-proposición de plato.

49. **Validador de trigger puede fallar con tipos inválidos**: `src/validador_trigger.py` hace `float(persona[campo])`, `float(presupuesto)` e `int(dias)` sin capturar `ValueError`/`TypeError`. Un trigger del LLM con un valor no numérico produce error no controlado (500) en lugar de `invalido`. El propósito exige rechazar esquema y tipos inválidos con revisión determinista.

50. **El chat devuelve el trigger crudo aunque el validador lo rechace**: `chat_intake.handler` valida y devuelve `revision`, pero también devuelve `trigger` original al cliente. El solver no se llama hasta `/planes` y allí se re-valida, pero el contrato de “solo un trigger válido pasa” queda expuesto al cliente y depende del segundo filtro.

## 8. Frontend

51. **Confirmación sin metas derivadas**: el propósito exige mostrar antes de optimizar las metas derivadas (rango de kcal, proteína g/día y restricciones declaradas). El `revision` que devuelve el chat solo contiene `estado`, `motivo` y `clamps`; no contiene `requerimientos` ni `metas` normalizadas. La pantalla de confirmación solo muestra objetivo, metas crudas y clamps.

52. **Formulario directo no pasa por confirmación**: `planDirecto()` en `frontend/app/page.tsx` llama a `pedirPlan(0)` inmediatamente al enviar el formulario. El propósito pide pantalla de confirmación antes de optimizar.

53. **Formulario directo no permite metas y sí objetivos que las exigen**: el formulario solo ofrece `min_costo`, `max_proteina`, `max_hierro`, `max_calcio` y `min_carbohidrato`. No envía `metas`. Los objetivos `max_*` y `min_*` requieren meta sobre su nutriente en el validador, por lo que son rechazados con 400. Faltan además `max_vitamina_a`, `max_vitamina_c` y `min_grasa`.

54. **Frontend no maneja el 400 de `/planes`**: `pedirPlan()` hace `setCanasta(await respuesta.json())` sin revisar `respuesta.ok`. Un cuerpo de error del validador (`estado: invalido`) se guarda como si fuera canasta y `CanastaVista()` intenta renderizarlo como plan.

55. **Frontend no muestra el menú semanal**: `canasta.menu` llega en la respuesta pero `CanastaVista()` nunca lo renderiza. El propósito exige plan semanal con recetas y pasos, además de la lista de compras y el disclaimer.

56. **Frontend no muestra rango de gasto**: muestra un solo `costo_alimentos` y `costo_total`. El propósito pide rango mínimo-máximo de gasto desde el solver.

## 9. Infraestructura, observabilidad y entrega

57. **Retención de logs solo en dos Lambdas**: `infra/observability.tf` crea log groups de 14 días solo para `scraper_vtex` y `scraper_sisap`. Silver, loader, planes y chat crean sus log groups automáticamente sin retención. El propósito exige retención de 14 días en todos los logs.

58. **Buckets S3 sin cifrado explícito en staging/resultados**: Bronze tiene configuración SSE-S3 y bloqueo público; staging y `lakehouse_results` tienen bloqueo público pero no configuración de cifrado explícita. El propósito exige cifrado en reposo.

59. **Fase actual declarada F0 pero F1-F4 ya implementadas**: `AGENTS.md` dice `Current phase: F0` y el roadmap de `Architecture.md` exige cerrar F0 antes de avanzar. En la máquina ya existen implementaciones de F1 (solver), F2 (lakehouse), F3 (chat y narrativa) y F4 (frontend), sin despliegue ni corrida de 7 días de F0. Es una diferencia de estado de fase respecto del propósito.

60. **MGA implementado pero documentación dice que sigue el camino superado**: `Architecture.md` sección 5 afirma que “el código aún entrega el camino superado de cortes enteros hasta que aterrice” MGA, mientras el ADR y `tasks_conversacional.md` dicen que MGA ya está implementado. El código real tiene ambos: MGA en la API y cortes heredados en el solver. La documentación está desalineada consigo misma.

## 10. Pendientes ya reconocidos en el propósito (diferencia real-pendiente)

61. **Resolución de entidades por EAN/SKU**: el propósito dice que el orden es EAN/SKU, diccionario de alias, fuzzy y revisión manual. El código solo implementa alias y fuzzy (`src/entidades.py`). EAN/SKU queda pendiente de un registro canónico.

62. **Revisión nutricional (gate F1)**: fórmulas, factores de actividad, metas, pisos y techos siguen en estado `propuesto`. `data/seguridad_config.json`, `data/catalogo_nutricional.json` y `Architecture.md` lo declaran pendiente. La implementación real usa esos valores propuestos sin nutricionista.

63. **Proteína por edad pendiente**: el código aplica 0.8 g/kg a toda edad. El propósito documenta la diferencia entre 0.83/0.95 g/kg del INS y deja la decisión pendiente.

64. **Techos pediátricos pendientes**: los límites superiores de hierro, calcio, vitamina A y C son valores de adultos; faltan valores por edad para menores.

65. **Taxonomía de actividad pendiente**: el trigger usa cuatro niveles PAL y la tabla de energía por edad CENAN-INS usa ligera/no ligera por área urbana/rural. La tabla está cargada (`energia_por_edad`) pero no se usa en las fórmulas.

66. **Rendimiento de cocción cargado pero no aplicado**: el catálogo guarda `rendimiento_coccion` TAFERA, pero solver y validador de menú trabajan en gramos comprados crudos. Convertir a gramos cocidos es una decisión pendiente.

67. **Porciones `50/3500 g` propuestas**: los límites de porción son valores propuestos sin fuente nutricional cerrada; el estado `estado_limites` es `propuesto`.

68. **Presupuesto para `min_carbohidrato`/`min_grasa` pendiente**: el código permite esos objetivos sin presupuesto y el propio propósito lo marca como decisión de producto abierta.

69. **Licencia de redistribución CENAN/INS pendiente**: el uso con cita está documentado, pero la confirmación formal de redistribución sigue pendiente.

70. **Free tier de Amplify, precios de Bedrock, modelo DeepSeek V3.2 y corrida de 7 días F0 pendientes**: corresponden a la ventana de despliegue y a decisiones mencionadas como pendientes en el propósito; la implementación local no puede verificarlas.

## Resumen de prioridad sugerida

- Corregir primero los bloqueantes de ejecución: puntos 1 a 12 (scraper VTEX, paquetes ZIP, claves DynamoDB, IAM, S3, lockfile, CORS, límite de Athena).
- Después alinear el pipeline: particiones UTC, ingesta sin duplicar schedules, alertas SNS del Silver y del Map, eliminación de filtros faltantes de disponibilidad.
- Luego alinear el producto: normalización de presentaciones en Silver, recálculo del menú, reglas de bandas 90-110 %, recetario en S3, interfaz con confirmación y menú semanal.
- Al final, cerrar los pendientes nutricionales y de despliegue que ya están reconocidos en `Architecture.md` y `AGENTS.md`.
