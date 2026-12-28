# Tasks de la actualizacion conversacional (persona individual, trigger validado, DeepSeek)

Rama de trabajo: nueva rama desde `main` despues de los merges de la seccion A. Implementa el modelo documentado en `Architecture.md` y `AGENTS.md` (rama `docs/objetivo-conversacional`): intake conversacional por persona, trigger con validador determinista, objetivos con lista blanca, DeepSeek V3.2 en Bedrock y regla de outlier robusto en Silver.

Todo el trabajo es local/teorico. Nada de despliegue: credenciales, terraform apply, corrida de 7 dias de F0, Amplify y promocion a prod quedan fuera de esta lista (ventana final, decision del usuario).

## A. Integracion de ramas (preliminar)

- [x] 1. Documentar el nuevo modelo en `Architecture.md` y `AGENTS.md` (rama `docs/objetivo-conversacional`, commits `e2ab107` y `abb300b`, pusheada).
- [x] 2. Mergear `fix/integracion-servidor` a `main`: catalogo servido desde DynamoDB (el cliente no manda precios), loader `NUTRI#`/`REQ#`, frontend sin `alimentos` en el request. Es diseno pre-conversacional; las secciones C-F lo ajustan.
- [x] 3. Mergear `docs/objetivo-conversacional` a `main` y crear la rama de implementacion desde `main` actualizado.

## B. Requerimientos por persona (formulas versionadas)

- [x] 4. Modulo `src/requerimientos.py`: adultos (18+) con Mifflin-St Jeor (peso, estatura, edad, sexo) x factor de actividad PAL (sedentario 1.2, ligero 1.375, moderado 1.55, alto 1.725, propuestos); menores con FAO/WHO/UNU 2004 por tramo de edad y sexo. Salida: requerimiento diario por nutriente MVP.
- [x] 5. Configuracion versionada de constantes y rangos de seguridad (JSON en el paquete del Lambda): proteina basal 0.8 g/kg, rangos de meta por objetivo (ej. 1.6-2.2 g/kg ganancia muscular), grasa 20-35% de la energia, carbohidratos piso 130 g/dia adultos, techos de seguridad por nutriente. Estado `propuesto`, pendiente de validacion nutricional. Sin inventar valores fuera de la fuente.
- [ ] 6. Ampliar los requerimientos de micronutrientes mas alla de los 4 grupos actuales de `dbo.requerimiento_diario` (ninos pequenos, adolescentes, adultos mayores), con fuente citada por fila. AVANZADA (rama `f1/micronutrientes-edad`): fuente oficial descargada del portal CENAN-INS Alimentacion Saludable (tablas de vitaminas 2011 y minerales 2014, citadas por fila) y cargada en `docs/ins_micronutrientes_edad.json` + `dbo.requerimiento_diario` (22 grupos nuevos, 88 filas; hierro con biodisponibilidad 10%, misma convencion). `grupo_micronutrientes` mapea edad/sexo a todos los tramos (1-3, 4-6, 7-8, 9, 10, 11, 12-13, 14, 15-17, 18-29, 30-49, 50-59, 60+). Infantes 0-11 meses y gestantes/lactancia quedan fuera de alcance documentado. Falta solo revision nutricional (gate F1).
- [x] 7. Tests: camino adulto (Mifflin-St Jeor con PAL) y camino menor (banda FAO/WHO/UNU).

## C. Trigger y validador

- [x] 8. Esquema del trigger JSON: persona (edad, sexo, peso kg, estatura cm, nivel de actividad), tipo de objetivo, meta (nutriente, operador, valor, base g/kg o absoluto), presupuesto semanal, alergias, exclusiones, dias. Enums en lista blanca.
- [x] 9. Validador determinista `src/validador_trigger.py`: esquema y enums, rangos fisiologicos plausibles, tamizaje fuera de alcance (embarazo, lactancia, condicion medica: declinar con disclaimer, sin llamar al solver), derivacion de metas desde el peso (g/kg -> g/dia) y clamps a la configuracion de seguridad. La decision de optimizar es del validador, no del LLM.
- [x] 10. Tests del validador: violaciones de esquema y enums, rangos implausibles, declinaciones fuera de alcance, clamps, datos faltantes.

## D. Solver y objetivos

- [x] 11. Lista blanca de objetivos en `src/solver.py`: `min_costo` (default); `max_proteina`, `max_hierro`, `max_calcio`, `max_vitamina_a`, `max_vitamina_c` (presupuesto obligatorio y techo de seguridad del nutriente maximizado); `min_carbohidrato`, `min_grasa` (pisos de seguridad y presupuesto). Sin presupuesto y con `max_*`: usar `min_costo` con las metas o pedir presupuesto.
- [x] 12. Metas como restricciones duras: pueden mover el borde de banda (proteina sobre 110%, carbos bajo 90%) sin violar pisos de seguridad.
- [x] 13. Infactible por meta: segunda corrida sin tope de presupuesto; si sigue infactible, devolver el conflicto identificado sin narrativa y dejar que el chat pida ajustar.
- [x] 14. Migracion a persona individual: el solver deja de recibir miembros de hogar y `escala_hogar`; los tests del hogar de 4 quedan como regresion hasta completar la migracion.
- [x] 15. Tests: piso de proteina desde el peso (ej. 2.2 g/kg), tope de carbos con piso de seguridad, max hierro con presupuesto, caso infactible por meta, determinismo por objetivo.

## E. LLM DeepSeek V3.2 y conversacion

- [x] 16. Cambiar el cliente de Bedrock de Claude Haiku a `deepseek.v3.2` en ambos roles (config `BEDROCK_MODEL_ID`). Verificar acceso al modelo, salida estructurada y precio como item de F0, sin desplegar. DeepSeek-V4.1-Flash-1214 no existe en Bedrock (ADR en `Architecture.md`).
- [x] 17. Rol intake: Lambda de conversacion sin estado; el estado del chat vive en la memoria del frontend y viaja en cada turno; salida trigger JSON o pregunta de seguimiento; sin costos, cantidades ni figuras nutricionales propias.
- [x] 18. Rol narrativa: ajustar la invocacion y los prompts existentes a `deepseek.v3.2` sin cambiar el contrato del validador de menu (2 intentos, fallback sin narrativa).
- [x] 19. Chat sin cache ni almacenamiento: solo el plan final normalizado entra a la cache bucketed.

## F. API y cupo

- [x] 20. Rutas `POST /conversacion` y `POST /planes` en `api_planes.py` y Terraform (routes, CORS al origen Amplify, throttling).
- [x] 21. Cupo diario `QUOTA#` cuenta turnos de chat y planes generados; limite de turnos por conversacion para acotar Bedrock.
- [x] 22. Tests de API: limite de turnos, throttling y cap global configurados.

## G. Cache de planes

- [x] 23. Actualizar `clave_plan`: requerimientos derivados, tipo de objetivo, metas normalizadas, presupuesto, alergias ordenadas, dias y version de precios, con bucketing 5-10%.
- [x] 24. Tests: dos personas distintas en el mismo bucket reciben planes que cumplen sus requerimientos, con el tipo de objetivo en la clave.

## H. Silver: outlier robusto

- [x] 25. Reemplazar la regla de saltos del 300% en `src/silver_lambda.py` por outlier robusto por producto sobre ventana movil: IQR (`Q1 - 1.5*IQR`, `Q3 + 1.5*IQR`) o z-score modificado con MAD; umbrales configurables, sin porcentaje fijo.
- [x] 26. Tests de la regla con casos etiquetados (alza real de El Nino vs dato sucio).

## I. Frontend

- [x] 27. Chat de intake con estado en memoria (React state), sin localStorage ni persistencia; formulario como alternativa directa.
- [x] 28. Pantalla de confirmacion con las metas derivadas (kcal, proteina g/dia, demas restricciones declaradas) antes de optimizar.
- [x] 29. Render de canasta, cantidades y costo desde el JSON del solver, nunca del texto del modelo; disclaimer visible de orientacion no medica.
- [x] 30. Completar la limpieza del request (nada de precios ni catalogo desde el cliente), retomando el trabajo de `fix/integracion-servidor`.

## J. Datos y pendientes arrastrados (no despliegue)

- [x] 31. Recetario: corregir nombres al canonico del solver (Aj fresco -> Aji fresco, Limn -> Limon, Habanas verdes -> Haba grano verde, Platanos -> Platano, etc.) y expandir de 25 a ~100 recetas; considerar que Leche evaporada, Huevos y Pescado bonito estan excluidos del solver por NULLs de CENAN. COMPLETADA (rama `f1/micronutrientes-edad`): 96 recetas nuevas peruanas compuestas solo con alimentos canonicos utilizables, sin alimentos excluidos (huevos, leche, espinaca, bonito); total 116 recetas, verificado contra el catalogo.
- [x] 32. Desperdicio TAFERA (% parte comestible) por fila: extraido con pymupdf desde `tafera_medidas.pdf` (914 filas), decisiones verificadas por codigo para los 43 canonicos (`scripts/cargar_desperdicio.py`); 24 alimentos con desperdicio real en `dbo.factor_conversion` y el catalogo; cafe, avena, lechuga y bonito quedan en 0 por ausencia en la tabla de unidades (documentado con fuente).
- [ ] 33. Revision nutricional formal (gate de F1): formulas, factores de actividad, rangos de meta, pisos y techos de seguridad.
- [ ] 34. Verificacion de licencia de redistribucion CENAN/INS.

## K. Correcciones del pipeline F2 y verificacion real

- [x] 35. SQL del lakehouse dividido en enunciados ejecutables (`sql/silver_precios_ddl.sql`, `sql/silver_mayorista_ddl.sql`, `sql/silver_merge.sql`, `sql/silver_merge_mayorista.sql`, `sql/gold_ddl.sql`, `sql/gold.sql`, `sql/carga_dynamodb.sql`); Gold ahora reconstruye el historial completo con `cambio_7d`, `cambio_30d`, `varianza_movil` e `indice_semanal` calculados con funciones de ventana (antes era INSERT acumulativo con duplicados y cambios nulos). `brecha_mayorista_min` queda nula pendiente de tabla de mapeo en el lakehouse (item abierto).
- [x] 36. ASL del pipeline completo: paso `ProcesarSilver` (el Lambda Silver ahora lista las particiones de Bronze del dia si no recibe llaves), pasos Athena `LimpiarGold`/`ConstruirGold`, `ConsultarGold` con `ResultSelector` que captura el `QueryExecutionId` para el cargador (antes `$.queryExecutionId` nunca se definia), y `FalloPipeline` a SNS en cada estado.
- [x] 37. Terraform: `templatefile` inyecta el SQL desde `sql/`; los schedules ya no requieren el mapa `consultas` (que no existia); `aws_eventbridge_rule` corregido a `aws_cloudwatch_event_rule` (provider 5.x); `terraform validate` pasa por primera vez.
- [x] 38. Cargador DynamoDB: lleva `cambio_7d`/`cambio_30d` cuando existen y `fuente` por defecto `gold`; corregido bug latente de `col["Label"]` tras el zip (nunca habia corrido contra AWS). El endpoint `GET /precios` expone el cambio semanal y el dashboard muestra "Mayores alzas de la semana".
- [x] 39. Verificacion real de extremo a extremo (rama `f1/verificacion-real`): `tests/test_real_catalogo.py` con catálogo real (desperdicio TAFERA incluido) y precios vigentes de la cadena local: canasta base min_costo de S/ 54.15 semanales (S/ 44.15 + margen abarrote) con cobertura >= 90%, y los 8 objetivos de la lista blanca resuelven en menos de 0.15 s. 9 alimentos excluidos con motivo. Tests deterministas con datos reales en `tests/test_real_catalogo.py`. Items `tasks_fase3.md` 18 y 21 cerrados.

## L. Variedad MGA (rama `f1/mga`)

- [x] 40. Motor MGA en el solver (`resolver_alternativas`): solucion optima, holgura de costo `(1+delta)*c*` (delta default 10%) y rotacion de objetivos lineales (Hop-Skip-Jump sobre la union de alimentos usados en pasos impares, maximizacion del costo dentro de la holgura en pares). Hallazgo documentado: maximizar la distancia L1 directa no es lineal (el valor absoluto es convexo) y el LP queda no acotado, por eso la rotacion usa las dos formas lineales exactas. 9 tests (determinismo, slack, diversidad, bandas en cada alternativa).
- [x] 41. API: `POST /planes` devuelve las K alternativas como JSON del solver mas la narrativa solo de la elegida; `narrar_alternativa` (int) y `nota_redaccion` (max 500 caracteres, como preferencia al rol narrativo, nunca como instrucciones) re-escriben el plan cacheado para narrar otra alternativa sin recorrer el solver.
- [x] 42. Frontend: seccion de alternativas casi iguales de baratas con boton "Ver menu de esta canasta" por alternativa y campo de indicaciones para el menu en la pantalla de confirmacion.
- [x] 43. Docs y ADR actualizados a la implementacion real (rotacion lineal, no L1). Los cortes de variedad (`cortes_variedad`) permanecen en el solver como ruta superada sin uso desde la API; su eliminacion queda pendiente de limpieza.

## M. Direcciones futuras acordadas (no implementadas)

- [x] 44. Canasta de ranuras con intercambio: `data/grupos_intercambio.json` con ~8 ranuras (min/max semanales y candidatos), restricción por ranura en el solver y máximo individual por candidato (anti-monopolio). Diagnostico completo con las 4 fuentes en `docs/diagnostico_intercambio.md`. IMPLEMENTADO (rama `f1/catalogo-intercambio`): mecanismo completo en solver y API + 29 candidatos nuevos cargados con fila CENAN completa (72 alimentos en DB y catálogo); los precios de los nuevos quedan para la próxima ingesta local. Precondiciones y estados en el diagnostico.
- [x] 45. Aporte calórico por producto: `kcal_aporte` por item del solver (suma verificada contra el total), columna kcal en el frontend; la meta `kcal <=` ya existe en el validador de trigger con clamp de déficit. IMPLEMENTADO (rama `f1/kcal-por-producto`): desglose con invariante de suma verificado por test y columna kcal en la lista de compras.
- [ ] 46. Menú con unidades caseras: convertir gramos del menú a medidas caseras TAFERA (medidas ya parseadas) en la capa narrativa, junto con la decisión del rendimiento de cocción.
- [ ] 47. Nivel de receta (post-MVP): solver elige platos; requiere nutrición por porción del recetario y metadatos de grupo/preparación.
- [ ] 48. Defensa anti-inyección por capas (OWASP + Bedrock Guardrails): screening determinista de entrada (`src/guardrails.py`: normalización Unicode, patrones de inyección ES/EN, lista blanca de tema, límites de mensaje), historial del cliente tratado como dato no confiable y delimitado, Bedrock Guardrails con denied topics y filtro de prompt-attack (`InvokeModelWithGuardrail`; verificar costo y cobertura en español en F0), scanner de salida del envelope fijo, validador de trigger como frontera de menor privilegio (ya existe) y monitoreo de tasa de rechazos. Smoke tests OWASP en español + benignos de dieta con tasa de falsos positivos medida. IMPLEMENTADO (rama `f3/anti-inyeccion`): capas deterministas integradas en chat y nota, guardrail provisionado en IaC con fallback; verificación en vivo del guardrail queda para la ventana F0.
- [x] 49. Historia de precios y dashboard de evolución: cargador escribe `HIST#{alimento}` diario (TTL 365 días), endpoint `GET /historia` por rango, tabla ordenada por mayor variación semanal con clic por fila, gráfico SVG propio con toggle Día/Mes/Año. Plan completo en `docs/plan_frontend_evolucion.md`. IMPLEMENTADO (rama `f4/frontend`): backend de soporte (`HIST#` diario, `GET /historia`, `contexto_plan`, `solo_revision`, `reintentar_narrativa` y metas derivadas), dashboard con tabla ordenable, gráfico SVG propio y selector Día/Mes/Año.
- [x] 50. Planificador chat-first: mosaico de 5 objetivos clásicos con defaults seguros, chat siempre visible y compacto (≤3 oraciones, ≤3 opciones) con el plan activo como contexto de request, confirmación unificada, CSS propio con tokens sin librerías, estados de carga/vacío/error y disclaimer persistente. Plan completo en `docs/plan_frontend_evolucion.md`. IMPLEMENTADO (rama `f4/frontend`): mosaico de 5 objetivos con defaults seguros, formulario avanzado de 8 objetivos, chat con estado en memoria y contexto del plan activo, confirmación unificada, pestañas Canasta/Menú/Alternativas, CSS con tokens y disclaimer persistente.
- [x] 48. Defensa anti-inyección por capas (OWASP + Bedrock Guardrails): screening determinista de entrada (`src/guardrails.py`: normalización Unicode, patrones de inyección ES/EN, lista blanca de tema, límites de mensaje), historial del cliente tratado como dato no confiable y delimitado, Bedrock Guardrails con denied topics y filtro de prompt-attack (`InvokeModelWithGuardrail`; verificar costo y cobertura en español en F0), scanner de salida del envelope fijo, validador de trigger como frontera de menor privilegio (ya existe) y monitoreo de tasa de rechazos. Smoke tests OWASP en español + benignos de dieta con tasa de falsos positivos medida. IMPLEMENTADO (rama `f3/anti-inyeccion`): capas deterministas integradas en chat y nota, guardrail provisionado en IaC con fallback; verificación en vivo del guardrail queda para la ventana F0.

## Puntos que solo el usuario puede ejecutar o aprobar


- Mergear las ramas en GitHub (secciones A) o dar la orden.
- Revision con nutricionista (gate de F1) de formulas, rangos y limites.
- Decidir si DeepSeek-V4.1-Flash-1214 es requisito duro (requiere auto-hospedaje fuera del modelo de costos; no se hace sin aprobacion y ADR).
- Abrir la ventana de despliegue cuando corresponda (fuera de esta lista).
