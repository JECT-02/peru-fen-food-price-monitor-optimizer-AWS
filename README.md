# Plataforma serverless de optimizacion nutricional y monitoreo de precios de alimentos en AWS

Plataforma cloud native construida sobre AWS que monitorea a diario los precios de alimentos basicos en Lima Metropolitana, comprende los datos y el objetivo de cada persona mediante un modelo de lenguaje controlado y calcula la canasta personal de minimo costo que cubre sus requerimientos nutricionales, o su objetivo explicito sujeto a restricciones validadas. Los planes se presentan en lenguaje natural con cocina peruana.

Principio rector del producto: el modelo de lenguaje comprende y redacta, un validador determinista decide y el optimizador calcula. El modelo nunca ejecuta el solver, nunca fija precios ni cantidades y nunca sustituye las reglas de negocio.

## Proposito

El proposito es convertir dos insumos normalmente separados, el precio diario de los alimentos basicos y la evidencia nutricional peruana, en una decision concreta, personal y economicamente viable para cualquier persona en Lima Metropolitana. La plataforma no se limita a mostrar cotizaciones ni a ofrecer consejos genericos: entiende la situacion de una persona, calcula matematicamente la canasta que cubre sus requerimientos al menor costo posible o bajo el objetivo que declare, y la traduce en una lista de compras, un menu semanal con cocina peruana y alternativas cercanas al optimo.

La idea central es que la orientacion nutricional sea accionable aun con presupuesto ajustado. El usuario no deberia tener que elegir entre comer y cubrir sus requerimientos, ni adivinar como sustituir un alimento que subio de precio. La plataforma monitorea esa variacion, la explica, y recalcula la canasta con los precios vigentes.

Principios que guian el diseno:

- Transparencia y trazabilidad: todo costo, cantidad y aporte nutricional proviene del optimizador y de las tablas de composicion, nunca del texto del modelo de lenguaje.
- Seguridad nutricional: formulas, pisos, techos y porciones viven en configuracion versionada y pasan por validadores deterministas; los casos fuera de alcance se rechazan con aviso.
- Privacidad por diseno: los datos personales y la conversacion no se almacenan ni se registran, en linea con la Ley 29733.
- Costo controlado: arquitectura serverless bajo costo fijo minimo, con cache, cuotas, limitacion de tasa y codigos alfa anonimos.
- Uso responsable de inteligencia artificial: el modelo comprende y redacta, pero no calcula ni decide; las fronteras son deterministas y auditables.
- Pertinencia local: fuentes peruanas de precios y composicion, recetas de cocina peruana y foco inicial en Lima Metropolitana.

## Origen de la idea

La idea nace de la interseccion de un problema real de la coyuntura peruana, una limitacion conocida de las guias nutricionales y una oportunidad tecnica concreta.

El problema de partida son los eventos de El Nino (ENSO), que alteran la produccion y el abastecimiento de alimentos basicos y provocan alzas bruscas de precios. Ante un shock de precios, las personas vulnerables suelen recortar porciones o sustituir alimentos sin criterio nutricional: cambian calidad nutricional por precio sin saber si la nueva canasta sigue cubriendo lo que necesitan. Al mismo tiempo, las guias dieteticas tradicionales son genericas y no incorporan el presupuesto disponible, los precios del dia, el peso, estatura, edad, sexo, actividad y objetivo de cada persona, ni restricciones como alergias o alimentos que no desea.

La idea de producto surge de combinar tres capacidades que hoy pueden convivir en una arquitectura serverless de bajo costo:

- El problema clasico de la dieta de minimo costo (formulacion de Stigler), resoluble de forma exacta y auditable mediante programacion lineal entera mixta con PuLP y HiGHS.
- El acceso a precios publicos de fuentes oficiales y minoristas (MIDAGRI SISAP y cadenas VTEX) y a tablas de composicion del CENAN/INS junto con requerimientos Minsa/INS y factores TAFERA, que permiten trabajar con datos peruanos.
- La capacidad de un modelo de lenguaje, servido en Amazon Bedrock, para conversar en lenguaje natural y redactar menus, siempre acotado por validadores deterministas y por un contrato de trigger estricto.

A partir de ahi el proyecto se plantea como una plataforma de monitoreo y optimizacion: vigila los precios dos veces al dia, los valida y publica para un dashboard de evolucion; cuando una persona pide un plan, conversa para entender sus datos y su meta, valida la solicitud, resuelve el modelo matematico y presenta una canasta semanal con recetas peruanas, lista de compras, rango de gasto y alternativas. El diseno evita que la flexibilidad del lenguaje natural comprometa la exactitud: el modelo nunca calcula, el validador decide y el optimizador resuelve.

En una vision posterior, fuera del alcance del MVP, la plataforma podria incorporar pronostico de precios, alertas, agregacion de hogares multipersona, expansion geografica y un modelo de optimizacion a nivel de receta con revision nutricional formal.

## Estado general

El repositorio contiene implementadas las fases F0 a F4 a nivel de codigo, infraestructura como codigo, datos de referencia, pruebas automaticas y frontend estatico. La fase activa es F4 y quedan gates de cierre pendientes de ejecucion real en AWS y de revision nutricional formal.

Lo implementado y verificado localmente sobre la rama main incluye:

- Ingesta de precios mayoristas (MIDAGRI SISAP) y minoristas (cadenas VTEX) hacia Bronze en S3.
- Pipeline lakehouse Bronze a Silver a Gold con Iceberg gestionado mediante SQL de Athena y validaciones en Polars dentro de la Lambda de Silver.
- Carga de resultados a DynamoDB para precios vigentes, historia diaria, catalogo nutricional, frescura, versionado, cache de planes, cuotas y codigos alfa.
- Optimizador MILP con PuLP y HiGHS empaquetado como Lambda ZIP, con objetivos acotados, metas validadas, bandas nutricionales, diversidad, alergias, ranuras de intercambio, alternativas MGA y desglose calorico por alimento.
- Conversacion de admision y narrativa de menu con Amazon Bedrock y DeepSeek V3.2, protegidas por capas deterministas y por Bedrock Guardrails.
- API HTTP con endpoints de conversacion, planes, precios e historia.
- Frontend Next.js con exportacion estatica, dashboard de evolucion de precios y planificador conversacional.
- Infraestructura Terraform para ambientes dev y prod, con CI en GitHub Actions y despliegue manual controlado.
- 31 modulos de prueba; ultima verificacion local: 377 pruebas y 111 subpruebas en verde, revision de formato y validacion de Terraform correctas y build del frontend correcto.

Gates pendientes antes de cerrar F4:

- Despliegue real en AWS dev y corrida de siete dias contra MIDAGRI y una cadena VTEX, con verificacion de acceso al modelo y precio de Bedrock, condiciones de free tier de Amplify y estimacion de costos.
- Revision nutricional formal de formulas, factores de actividad, rangos de metas, topes de seguridad y porciones.
- Verificacion en vivo de Bedrock Guardrails y de los campos de uso de tokens.
- Pruebas end-to-end en navegador.
- Activacion y verificacion de alertas de AWS Budgets en AWS.
- Promocion del ambiente prod.

## Que resuelve

Los eventos de El Nino (ENSO) producen alzas bruscas en alimentos basicos. Las personas vulnerables reducen porciones o sustituyen alimentos sin criterio nutricional, y las guias dieteticas genericas no se adaptan al presupuesto ni a objetivos personales.

La plataforma entrega una canasta semanal personal o del horizonte solicitado, con minimo costo por defecto o con un objetivo explicito (mas proteina, mas hierro, menos carbohidratos, menos grasa, entre otros), respetando requerimientos nutricionales, presupuesto, alergias, exclusiones, diversidad y porciones razonables. El resultado se presenta como lista de compras, menu semanal con recetas peruanas, alternativas cercanas al optimo y un dashboard de precios con historia y alertas por saltos relevantes.

Alcance del MVP:

- Geografia: Lima Metropolitana.
- Unidad de consumo: una persona. La agregacion familiar multipersona queda pospuesta.
- Publico: adultos sanos y menores cuyos datos ingresa un adulto. Embarazo, lactancia y condiciones medicas se rechazan con aviso y sin llamada al solver.
- Dos tipos de usuario: invitado y cuenta. El invitado usa el planificador sin nombre ni apellido, con limite de 5 mensajes por dispositivo y sin persistencia de sus datos; la conversacion tampoco se almacena ni se registra en logs. Las cuentas las crea solo el titular en Cognito (sin registro publico), no tienen limite por usuario y guardan su perfil y su historial de planes con consentimiento conforme a la Ley 29733.
- Aviso visible: herramienta de orientacion, no asesoramiento medico.

## Arquitectura

| Capa | Servicio | Implementacion |
|---|---|---|
| Programacion | EventBridge Scheduler | 05:00 y 21:00 hora de Lima, equivalentes a 10:00 y 02:00 UTC |
| Orquestacion | Step Functions | Estado Map por fuente, reintentos, integracion nativa con Athena, alertas de datos a SNS y ruteo de fallos a SNS mediante regla de EventBridge |
| Ingesta | Lambda Python con httpx, fuera de VPC | Un conector por fuente, empaquetado ZIP |
| Bronze | S3 | Respuesta cruda inmutable con metadatos de fuente, fecha, estado HTTP y hash, particionada por anio, mes, dia y hora en UTC |
| Silver | S3, Iceberg, Glue Data Catalog, Athena | Lambda en Polars normaliza presentaciones, resuelve entidades y valida; los validos se escriben como Parquet en staging y Athena los fusiona en la tabla Iceberg; los fallidos van a cuarentena |
| Gold | S3, Iceberg, Glue Data Catalog, Athena | Metricas diarias, cambios a 7 y 30 dias, varianza, indice semanal y brecha mayorista-minorista mediante SQL de Athena |
| Serving | DynamoDB on-demand | Precios vigentes, historia diaria, catalogo nutricional, frescura, version de ingesta, cache de planes, cuotas y codigos alfa |
| Optimizador | Lambda ZIP con PuLP y highspy | Se ejecuta por solicitud despues de que el validador de trigger aprueba el caso |
| Recetas | S3 y archivo de recetario versionado | Recuperacion por filtro de ingredientes, sin base vectorial |
| Modelo de lenguaje | Amazon Bedrock con DeepSeek V3.2 | Dos roles con el mismo modelo: admision conversacional y narrativa de menu |
| API | API Gateway HTTP API y Lambda | POST /conversacion, POST /planes, GET /precios y GET /historia |
| Frontend | Next.js con exportacion estatica en Amplify Hosting | Dashboard de precios y planificador conversacional, sin librerias de UI ni graficos externos |
| Observabilidad | CloudWatch Logs, EventBridge, SNS y AWS Budgets | Retencion de logs de 14 dias, alertas por fallos y por pico de rechazos de guardrail, presupuesto mensual de 10 USD |
| Infraestructura y CI/CD | Terraform y GitHub Actions | Ambientes dev y prod, empaquetado de Lambdas y despliegue manual controlado |

Todas las Lambdas usan empaquetado ZIP, arquitectura arm64 y runtime Python 3.12. No se aprovisionan VPC, NAT, Aurora, pgvector, OpenSearch, Kinesis, Glue Data Quality, Glue ETL, Spark, PyIceberg ni imagenes de contenedor en ECR.

## Flujo de datos

1. EventBridge Scheduler dispara la maquina de estados dos veces al dia.
2. Cada scraper consulta su fuente, aplica control de trafico (categorias acotadas, lotes de 50, cabeceras realistas, espera aleatoria de 2 a 5 segundos y retroceso exponencial) y escribe la respuesta cruda en Bronze con metadatos.
3. La Lambda de Silver lee la particion UTC de Bronze, normaliza presentaciones a precio real por kilogramo o litro con reglas explicitas para malla, bolsa, granel, unidad y paquete, separa precio regular y promocional, marca productos agotados como no disponibles, resuelve entidades con diccionario de alias y coincidencia difusa, y aplica reglas de validacion: nulos, precios negativos y valores atipicos robustos por producto en ventana movil con cercas IQR o puntaje z modificado con MAD. Los registros invalidos van a cuarentena y disparan alerta SNS sin detener el flujo.
4. Los registros validos se escriben como Parquet en staging, expuestos como tabla externa de Athena, y Step Functions ejecuta la fusion SQL hacia Silver en Iceberg. La carga inicial de tablas Iceberg y el mapeo mayorista son idempotentes en cada corrida.
5. Gold se construye desde Silver validado con SQL de Athena: minimo, maximo y mediana diarios por alimento canonico, cambios a 7 y 30 dias, varianza movil, indice semanal, alerta de salto valido segun umbral configurable y brecha mayorista-minorista solo entre precios por kilogramo con factores explicitos de presentacion y margen.
6. El cargador final de la maquina de estados lleva Gold a DynamoDB: precios vigentes, historia diaria con retrocarga de hasta 365 dias y TTL de 365 dias, catalogo nutricional, frescura por fuente, version de ingesta y ultima presentacion observada por SKU.
7. La API atiende la conversacion, genera planes con cache por cubetas, sirve precios y entrega series historicas para el dashboard.
8. El frontend consulta la API y renderiza el dashboard y el planificador con estado local en memoria.

Convencion temporal: todas las fechas del pipeline son UTC. Las corridas de 02:00 y 10:00 UTC corresponden a las 21:00 y 05:00 de Lima; el dia calendario de Lima en la corrida de 21:00 corresponde a la fecha UTC siguiente.

## Fuentes de datos y datos de referencia

### Fuentes de precios

- MIDAGRI SISAP mayorista como linea base oficial. Incluye historico de seis meses cargado en Bronze y mapeo de 29 filas por producto y variedad hacia alimentos canonicos; las presentaciones no cotizadas por kilogramo y las variedades sin alimento canonico se excluyen.
- Cadenas minoristas VTEX: Plaza Vea, Metro y Wong mediante el endpoint publico de busqueda de catalogo. Vivanda queda excluida porque su configuracion de rastreadores declara prohibicion total; Tottus y cualquier fuente no VTEX quedan fuera hasta validar ruta tecnica y legal.
- Control de trafico: categorias acotadas, lotes de 50, cabeceras realistas, espera aleatoria, retroceso exponencial y revision de terminos de uso y archivo de rastreadores.

### Composicion de alimentos y recetario

- Composicion: Tablas Peruanas de Composicion de Alimentos CENAN/INS. El catalogo versionado contiene 73 alimentos con los ocho nutrientes del MVP, factor de desperdicio TAFERA por fila, grupo, limites de porcion y rendimiento de coccion como referencia. Los alimentos con composicion incompleta quedan fuera del optimizador con motivo explicito.
- Nutrientes del MVP: kcal, proteina, grasa, carbohidrato, hierro, calcio, vitamina A y vitamina C.
- Desperdicio: factores TAFERA aplicados por fila en el modelo; 24 alimentos de canasta tienen factor real y algunos quedan en cero por no tener unidad de consumo en la fuente.
- Recetario: 116 recetas en archivo versionado, recuperables por ingredientes de la canasta mediante filtro determinista.
- Conversion de unidades: factores propuestos para productos vendidos por unidad o atado (huevos, pan, lechuga, maiz, apio, beterraga y ajo), pendientes de verificacion contra etiquetas y fichas de proveedor.
- Ranuras de intercambio: ocho ranuras definidas en archivo versionado con rangos semanales y candidatos por ranura; los rangos y limites son propuesta pendiente de revision nutricional. Los precios de todos los terminos del catalogo se consultan en la ingesta.

### Requerimientos nutricionales

Los requerimientos se calculan por persona a partir de datos antropometricos con configuracion versionada:

- Adultos de 18 anos o mas: energia basal Mifflin-St Jeor por peso, estatura, edad y sexo, multiplicada por factor de actividad fisica (sedentario, ligero, moderado o alto).
- Menores: ecuaciones por banda de edad FAO/OMS/UNU con coeficientes de Schofield, valores de actividad fisica de las tablas 4.5 y 4.6 de FAO/OMS/UNU 2004 por edad y sexo, y factor de crecimiento de 1.01 recomendado en la seccion 4.4. Menores de seis anos usan la categoria moderada publicada; sedentario y ligero se mapean a actividad ligera, moderado a moderada y alto a intensa.
- Proteina basal: 0.8 gramos por kilogramo de peso real al dia para toda edad, con rango de metas de 0.8 a 2.2 gramos por kilogramo y topes de seguridad.
- Grasa: 20 a 35 por ciento de la energia, referencia 25 por ciento.
- Carbohidrato: cubre la energia restante despues de proteina y grasa, con piso de seguridad de 130 gramos diarios aplicado a toda edad.
- Micronutrientes: tablas Minsa/INS por edad y sexo, 22 grupos etarios y de sexo, con hierro al 10 por ciento de biodisponibilidad.
- La tabla CENAN-INS de energia por edad exacta (264 filas) se carga como referencia para revision nutricional; el codigo usa las formulas.
- Configuracion de seguridad propuesta en archivo versionado: tolerancia nutricional base de 90 a 110 por ciento, deficit y superavit maximos de 20 por ciento, referencia energetica para escalar ranuras de 2000 kcal, fraccion de proteina para tope de ranuras de 0.25, factor de crecimiento y limites superiores de micronutrientes.

## Optimizador MILP

Variables: gramos comprados por alimento (continuas no negativas) y seleccion binaria por alimento, vinculadas por porcion minima practica y tope de palatabilidad.

Objetivo unico por corrida desde lista blanca:

- min_costo como objetivo por defecto.
- max_proteina, max_hierro, max_calcio, max_vitamina_a y max_vitamina_c con presupuesto obligatorio y tope de seguridad del nutriente.
- min_carbohidrato y min_grasa con pisos de seguridad y presupuesto opcional; la obligatoriedad de presupuesto para estos dos objetivos queda como decision de producto pendiente.

Restricciones y mecanismos implementados:

- Bandas nutricionales base de 90 a 110 por ciento del requerimiento, con techos solo donde hay riesgo real; para kcal se usa un rango alrededor del requerimiento.
- Metas provenientes de un trigger valido entran como restricciones duras; el validador de trigger deriva los gramos desde el peso y los acota a la configuracion de seguridad, de modo que el solver nunca recibe cifras crudas del modelo.
- Las metas pueden mover un borde de la banda (proteina por encima de 110 por ciento o carbohidrato por debajo de 90 por ciento) sin atravesar pisos de seguridad.
- Diversidad minima de dos fuentes de proteina y tres vegetales mediante restricciones de grupo sobre las variables binarias.
- Limites por alimento y por grupo para evitar soluciones irreales; los topes de porcion son semanales y se escalan por dias entre siete para horizontes distintos de una semana.
- Presupuesto semanal escalado por dias entre siete.
- Excepciones por alergias y exclusiones declaradas por alimento o grupo como restricciones duras.
- Abarrotes de despensa (aceite, sal, ajo y condimentos) como margen fijo prorrateado fuera del solver, escalado por dias entre siete.
- Ranuras de intercambio con minimos y maximos semanales por ranura y maximo por candidato, escalados por energia diaria; las ranuras sin candidatos disponibles reportan infactibilidad nombrando la ranura.
- Agotados excluidos; alimentos sin precio excluidos y registrados; datos desactualizados usan el ultimo precio y exponen su antiguedad; alimentos cotizados por litro se excluyen del solver en gramos por falta de conversion de densidad validada.
- Caso infactible por presupuesto: segunda corrida sin tope de presupuesto para informar el costo minimo viable del dia. Si sigue infactible por una meta, se devuelve el conflicto sin narrativa y el chat pide ajustar.
- Variedad mediante generacion de alternativas MGA: se fija el costo optimo, se agrega holgura de costo configurable (10 por ciento por defecto), se conservan todas las restricciones y se rotan objetivos lineales (Hop-Skip-Jump sobre alimentos usados en alternativas previas y maximizacion de costo dentro de la holgura). El resultado son K alternativas deterministas (K configurable, 3 por defecto), todas validas y distintas, con la optima de menor costo. La narrativa se genera solo para la alternativa elegida y puede solicitarse bajo demanda.
- Desglose calorico por alimento calculado como kcal por 100 gramos por factor de desperdicio por gramos, verificado contra el total de nutrientes.
- Determinismo garantizado por orden fijo de variables y version fijada de HiGHS; un mismo trigger produce la misma canasta.
- Rechazo de alimentos: excluir un alimento agrega una exclusion y vuelve a resolver; rechazar un platillo pide otra preparacion con los mismos ingredientes de la canasta y la valida sin ejecutar el solver.
- Como direccion futura, fuera del MVP, se contempla un modelo a nivel de receta y optimizacion multiobjetivo lexicografica o por restricciones epsilon; no estan implementados.

## Inteligencia artificial controlada

Un solo modelo, DeepSeek V3.2 en Amazon Bedrock con identificador deepseek.v3.2, cumple dos roles:

1. Admision conversacional: conversa, recoge edad, sexo, peso, estatura, actividad, alergias, presupuesto, objetivo y dias, y devuelve un trigger estructurado o una pregunta de seguimiento. No calcula costos, cantidades ni cifras nutricionales y no decide ejecutar el solver.
2. Narrativa de menu: recibe solo el JSON del solver y las recetas filtradas, y devuelve un menu estructurado por dias y comidas con ingredientes, gramos y pasos. Solo puede usar ingredientes del solver y abarrotes basicos; no produce costos, cantidades ni cifras nutricionales propias.

Contrato del trigger: esquema fijo con enumeraciones acotadas para persona (edad, sexo, peso, estatura, actividad, embarazo, lactancia, condiciones medicas), tipo de objetivo, meta (nutriente, operador, valor, base en gramos por kilogramo o absoluta), presupuesto semanal, alergias, exclusiones y dias.

Validador de trigger determinista: valida esquema y enumeraciones, verifica rangos fisiologicos plausibles, rechaza embarazo, lactancia y condiciones medicas con el aviso correspondiente sin llamar al solver, deriva restricciones numericas desde el peso y las acota a la configuracion de seguridad. Solo un trigger valido llega al optimizador.

Validador de menu determinista: revisa ingredientes y gramos contra la salida del solver, recalcula costo y nutricion con las tablas y rechaza invenciones. Ante discrepancia regenera hasta dos intentos; si persiste, devuelve el plan del solver sin narrativa. Tambien valida re-propuestas de platillo con los mismos ingredientes de la canasta.

Defensa contra inyeccion en capas:

- Cribado determinista de entrada: normalizacion Unicode, deteccion de patrones de inyeccion en espanol e ingles, lista blanca tematica de dieta, cribado determinista de embarazo, lactancia y condiciones medicas, y limites de mensajes (1000 caracteres por mensaje y 10 mensajes de estado).
- Endurecimiento del prompt: alcance solo dietetico, prohibicion de revelar instrucciones y delimitacion del historial enviado por el cliente como dato no confiable, reinsertado por el servidor al final privilegiado.
- Bedrock Guardrails con temas denegados fuera de alcance, filtros de contenido y filtro de ataques al prompt, aplicado a la admision y a la narrativa; al intervenir devuelve respuesta segura fija. Su costo y cobertura en espanol se verifican en la ventana de despliegue.
- Escaneo de salida del sobre fijo mensaje y trigger: sin URL, sin imagenes, sin eco de instrucciones y con limite de longitud; ante fallo devuelve respuesta generica segura.
- El validador de trigger con clamps como frontera de minimo privilegio; ninguna manipulacion conversacional altera precios, cantidades ni cifras nutricionales.
- Monitoreo de tasa de rechazo con filtros de metrica en logs que alimentan una alarma SNS, sin contenido personal.

Cache de planes sin datos personales:

- La solicitud normalizada se agrupa en cubetas mas estrechas que la tolerancia nutricional: requerimientos derivados, tipo de objetivo, metas, presupuesto, alergias ordenadas y dias. El solver corre con el valor de la cubeta, no con el valor exacto del usuario.
- La clave incluye todos los parametros que entran al solver, los pisos y techos derivados, las ranuras, el margen de abarrotes, alergias agrupadas por hash, exclusiones ordenadas, la version de precios derivada del servidor y la version de ingesta; se ignora cualquier version enviada por el cliente. La clave es un SHA-256 y la privacidad proviene del agrupamiento en cubetas.
- TTL de 24 horas con filtro de expiracion en lectura porque DynamoDB puede tardar hasta 48 horas en eliminar.
- La conversacion nunca se almacena ni se cachea.

Control de costos:

- Limitacion de tasa en API Gateway y tope diario global de turnos, planes y tokens de Bedrock para todo el trafico.
- Invitados: identificador anonimo del navegador almacenado solo como hash SHA-256 en `ALPHA#{hash}`, con limite de 5 mensajes de usuario y tope configurable de tokens; sin nombre ni apellido.
- Cuentas: sin limite de mensajes ni tokens por usuario; el tope diario global y la limitacion de tasa siguen siendo el control de costo vinculante.
- Mensaje fijo al agotar un limite de invitado o el cupo global.
- Sin registro ni almacenamiento de direcciones IP, cuerpos de solicitud, conversaciones ni respuestas del modelo.

## API y modelo de servicio

Endpoints publicados por API Gateway HTTP API con CORS restringido al dominio del frontend:

- Rutas de invitado: POST /conversacion (turnos de admision conversacional, con contexto opcional del plan activo y `alpha_code`; sin nombre ni apellido obligatorios) y POST /planes (genera el plan; acepta vista previa `solo_revision`, eleccion de alternativa a narrar y reintento de narrativa; la version de precios se deriva en el servidor).
- Rutas de cuenta, protegidas por autorizador JWT de Cognito: POST /cuenta/conversacion, POST /cuenta/planes, GET/PUT /cuenta/perfil y GET /cuenta/planes (historial de planes). Las cuentas se crean solo por el titular en un User Pool con auto-registro desactivado.
- GET /precios: tabla de precios para el dashboard, con indicadores y alerta de salto.
- GET /historia: serie diaria de precios por alimento y rango en dias, acotada a 365 dias y con granularidad dia, mes o anio en el cliente.

Claves de DynamoDB en la tabla de servicio on-demand:

- PRICE#alimento: precio minimo y maximo vigente, fecha del precio, fuente, cambio y unidad, con clave de ordenamiento constante actual.
- HIST#alimento: historia diaria de minimo, maximo, mediana y fuente por fecha, con TTL de 365 dias y retrocarga de hasta 365 dias desde Gold.
- NUTRI#alimento: composicion por 100 gramos, factor de desperdicio, rendimiento de coccion, grupo, limites de porcion.
- META#freshness#fuente: fecha de la ultima ingesta exitosa por fuente, escrita por Silver desde la particion UTC de Bronze, con TTL de 48 horas.
- META#version: marca de tiempo ISO UTC de la ultima corrida de Silver con filas validas, usada como version de precios del lado del servidor.
- META#presentacion#sku: ultima presentacion observada por SKU para alertar cambios, sin TTL.
- CACHE#hash: plan cacheado con TTL.
- QUOTA#fecha: contador diario de turnos, planes y tokens, con TTL.
- ALPHA#hash: contador de mensajes y tokens por dispositivo invitado, con TTL.
- USER#sub: perfil de cuenta (persona, alergias, exclusiones, dias, preferencia de menu y nombre visible opcional), escrito solo por la cuenta autenticada y borrado con la cuenta.
- PLAN#sub#plan_id: historial resumido de planes de la cuenta, escrito solo por la cuenta autenticada y borrado con la cuenta.

Las formulas y constantes viven en configuracion versionada del paquete de la Lambda y los requerimientos se recalculan por solicitud. Los invitados no tienen perfil ni conversacion almacenados; las cuentas solo persisten perfil e historial de planes.

## Frontend

Aplicacion Next.js 15 con React 19, exportacion estatica y hoja de estilos propia con tokens de diseno; sin Tailwind ni librerias de interfaz o graficos.

Dashboard de precios en la ruta raiz y en /dashboard:

- Tabla ordenable por mayor variacion absoluta de siete dias, con busqueda por nombre, columnas de minimo, maximo, mediana, cambio de siete dias y tienda del minimo, y seleccion por clic de fila.
- Grafico SVG propio de linea de precio minimo y barras de rango minimo-maximo por dia, con selector de granularidad dia, mes y anio y tooltips nativos.
- Aviso de edad de datos y frescura por fuente, indicacion de cobertura parcial cuando la serie es mas corta que el rango pedido, estado vacio con horarios de ingesta, carga con esqueleto y error con reintento.

Planificador chat-first en /planificador:

- Modo invitado por defecto, sin nombre ni apellido, con aviso de limite de mensajes; inicio de sesion opcional con Cognito para cuentas creadas por el titular, que carga el perfil guardado y muestra el historial de planes.
- Mosaico de objetivos clasicos con seleccion multiple que arma el trigger con valores seguros del validador y salta a la confirmacion unificada; "Mis datos" reune persona, alergias y exclusiones.
- Chat siempre visible, compacto (maximo tres oraciones y hasta tres opciones), que usa el plan activo como contexto de solicitud y lo descarta; las cuentas no tienen limite de turnos.
- Pantalla de confirmacion unificada con persona, objetivo, metas derivadas por el servidor, campo de indicaciones de menu de hasta 500 caracteres y solicitud de re-proposicion de platillo.
- Resultado con pestanas de canasta, menu semanal y alternativas: lista de compras con gramos en crudo, costo y kcal por alimento, rango de gasto, excluidos y aviso de datos; menu por dia y comida con ingredientes en crudo y pasos, y boton de reintentar narrativa si falto; tarjetas de alternativas comparables con costo y diferencias y boton para narrar la alternativa elegida.
- Accesibilidad: tablas semanticas, regiones activas para el chat, etiquetas en formularios, validacion tras la interaccion, diseno mobile-first y enlace de salto al contenido.
- Reglas: todo dato visible proviene del JSON del solver o de la API, nunca del texto del modelo salvo el mensaje de chat; en invitados solo se guarda el identificador anonimo del dispositivo en `localStorage`; en cuentas el token vive en `sessionStorage`; aviso de orientacion no medica visible en todas las vistas.

## Infraestructura como codigo y CI/CD

Terraform define dos ambientes, dev y prod, con estado remoto en S3 versionado y cifrado y bloqueo por archivo. Recursos aprovisionados:

- Buckets S3 para Bronze, staging, resultados de Athena y recetario, con bloqueo de acceso publico y cifrado.
- Lambda de scraping VTEX, Lambda de scraping SISAP, Lambda de Silver, Lambda cargadora a DynamoDB, Lambda de catalogo nutricional, Lambda de planes y Lambda de chat, todas arm64 con Python 3.12.
- Maquina de estados de Step Functions con estado Map por fuente, ejecucion de SQL de Athena, carga a DynamoDB y carga de catalogo.
- Dos programaciones de EventBridge Scheduler en cron 10:00 y 02:00 UTC.
- API Gateway HTTP API con las cuatro rutas y limitacion de tasa.
- Tabla DynamoDB on-demand con clave compuesta y TTL.
- Grupo de trabajo de Athena con limite de escaneo de 100 MB por consulta y base de datos de Glue Data Catalog.
- Topico SNS con suscripcion por correo, regla de EventBridge para fallos del pipeline, filtros de metrica de rechazos de guardrail y alarma SNS, y presupuesto mensual de 10 USD con alertas.
- Guardrail de Bedrock con version publicada y parametros en Systems Manager Parameter Store por ambiente, incluidos codigos alfa hasheados.
- Aplicacion de Amplify Hosting con rama principal de produccion y especificacion de compilacion en linea; el origen CORS de la API se deriva del dominio de Amplify. El dominio personalizado queda fuera por decision de costo y se usa el subdominio por defecto.
- Roles IAM de minimo privilegio separados por funcion.

GitHub Actions:

- Integracion continua en cada push a main y pull request: pruebas unitarias con unittest, verificacion de formato de Terraform, validacion de Terraform sin backend y build estatico del frontend con Node 22.
- Despliegue manual por eleccion de ambiente: empaqueta Lambdas, asume rol de AWS, inicializa estado remoto, ejecuta plan y aplica cambios. Requiere rol de despliegue, region, bucket de estado y archivos de variables por ambiente.

Documentacion operativa: runbook de despliegue F0 en docs/despliegue_f0.md; bitacora de corridas y decisiones en docs/bitacora.md; mantenimiento de Iceberg con OPTIMIZE y VACUUM en sql/mantenimiento_iceberg.sql, ejecutado periodicamente desde el runbook hasta que el volumen justifique programarlo.

## Seguridad, privacidad y costos

- Cumplimiento de la Ley 29733: los datos de invitados y la conversacion nunca se persisten, registran ni almacenan. Las cuentas guardan solo perfil e historial de planes bajo su sujeto de Cognito, con consentimiento y borrado con la cuenta; la conversacion nunca se guarda y el nombre visible no llega al solver ni a la cache.
- Sin direcciones IP almacenadas. La proteccion de costos se apoya en limitacion de tasa, contador diario global, cache de planes y codigos alfa anonimos con hash; no se agrega WAF ni bloqueo por IP sin aprobacion y registro en ADR.
- Cifrado en reposo y en transito, minimo privilegio IAM, retencion de logs de 14 dias, sin tableros ni metricas personalizadas salvo la excepcion registrada de filtros de rechazo de guardrail.
- Presupuesto mensual de 10 USD con alerta; sin VPC ni NAT.
- Costo fijo estimado con cero a un usuario: 0.50 a 3 USD mensuales (S3, Athena, Glue Data Catalog, CloudWatch Logs y Amplify). Bedrock DeepSeek V3.2 es pago por uso y el principal costo variable; el precio y el acceso al modelo se validan en F0.
- Plan B ante tasa de exito menor a 90 por ciento sostenida por siete dias: Fargate con proxy pagado, que requiere imagen de contenedor en ECR y aprobacion con ADR, o reduccion de alcance a MIDAGRI y fuentes abiertas.

## Pruebas y calidad

La suite cubre:

- Validador de trigger: esquema, enumeraciones, rangos plausibles, rechazo de fuera de alcance, clamps de metas y datos faltantes.
- Requerimientos: ruta adulta con Mifflin-St Jeor y factor de actividad, ruta de menores con Schofield, PAL y crecimiento, micronutrientes por edad y sexo, energia por edad.
- Solver: adulto de 2000 kcal, infactible, alergias, presupuesto minimo, piso de proteina por peso, techo de carbohidrato con piso de seguridad, determinismo, objetivos con presupuesto, ranuras de intercambio, alternativas MGA y desglose calorico.
- Normalizacion y presentaciones: bolsa de malla, bolsa, granel, unidad y paquete con conjunto etiquetado.
- Datos: reglas de validacion de Silver incluida la regla robusta de atipicos, cuarentena, alertas por cero filas, cambio de esquema y cambio de presentacion.
- Menu: casos de alucinacion inducida y re-propuesta de platillo.
- Cache: dos personas distintas en la misma cubeta reciben plan que cumple sus requerimientos y el tipo de objetivo forma parte de la clave.
- API: limite de turnos, limitacion de tasa, cuota diaria global, codigos alfa, permisos y contratos de planes, precios e historia.
- Guardrails: bateria de inyeccion estilo OWASP traducida a espanol, extraccion de prompt, codificaciones, historial falsificado y mensajes dieteticos benignos con tasa de falsos positivos medida.
- Escalado temporal: topes de porcion y presupuesto por dias entre siete.
- Lakehouse: contratos de SQL, DDL, mapeo mayorista, carga de catalogo y contratos de infraestructura.
- Flujo end-to-end de backend en tests/test_e2e_flujo.py: admision, validacion de trigger, solver, validacion de narrativa, cache y precios.
- Empaquetado de Lambdas con verificacion de tamano frente al limite de 250 MB descomprimidos.

Pendientes de prueba: end-to-end en navegador real para el gate de F4 y corrida de siete dias en AWS.

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| Architecture.md | Fuente de verdad de alcance, arquitectura, fases y decisiones |
| AGENTS.md | Reglas de trabajo, decisiones tecnicas fijas, privacidad, pruebas y tabla de decisiones |
| mistakes.md | Registro de brechas y errores vigentes detectados en auditorias |
| src | Modulos Python de scrapers, normalizacion, validacion, requerimientos, solver, cache, API, chat, guardrails, cuotas, catalogo y carga a DynamoDB |
| data | Catalogo nutricional, configuracion de seguridad, grupos de intercambio, factores de conversion y recetario |
| infra | Terraform de los ambientes, maquina de estados de Step Functions y configuracion de guardrail |
| sql | DDL y SQL de Athena para staging, Silver, Gold, mapeo mayorista, carga y mantenimiento de Iceberg |
| frontend | Aplicacion Next.js con dashboard, planificador, componentes y estilos con tokens |
| tests | Suite de pruebas unitarias, de contratos y end-to-end de backend |
| docs | Especificaciones de frontend, plan de evolucion, runbook de despliegue, bitacora, diagnostico de intercambio y fuentes legales |
| scripts | Extraccion y carga de datos CENAN, Minsa y TAFERA, empaquetado de Lambdas y utilidades de entorno |
| .github | Flujos de integracion continua y despliegue |

## Hoja de ruta y estado por fase

| Fase | Alcance | Estado |
|---|---|---|
| F0 | Terraform dev, S3, IAM y dos Lambdas ZIP; corrida real de siete dias contra MIDAGRI y una cadena VTEX; verificacion de Amplify, acceso y precio de DeepSeek V3.2 y estimacion de costos | Codigo e infraestructura listos; despliegue y corrida de siete dias pendientes |
| F1 | Optimizador MILP en Lambda ZIP con PuLP y highspy, tolerancias, alternativas, infactible, pruebas, lista blanca de objetivos y contrato de trigger; formulas y seguridad propuestas para revision nutricional | Implementado; revision nutricional pendiente |
| F2 | EventBridge, Step Functions, Bronze a Silver a Gold en Iceberg con SQL de Athena, validaciones en Silver, cuarentena, mantenimiento Iceberg, DynamoDB, alertas SNS mediante EventBridge y GitHub Actions | Codigo presente; validacion en vivo ligada a la ventana de despliegue |
| F3 | Recetas en S3, recuperacion por ingredientes, admision y narrativa con DeepSeek V3.2, validador de trigger, validador de menu, cache por cubetas, limitacion de tasa y tope diario global | Implementado; verificacion en vivo de guardrails y tokens pendiente |
| F4 | Frontend conversacional, planificador, pruebas end-to-end, alertas de Budgets y promocion a prod | En progreso; gates de navegador, AWS y prod pendientes |
| F5 | Pronostico de precios, alertas, agregacion familiar, expansion geografica y revision nutricional formal | Fuera del alcance del MVP |

## Decisiones y pendientes abiertos

Decisiones fijadas y registradas en los ADR de Architecture.md, entre otras: sin Aurora ni pgvector, sin OpenSearch ni Kinesis, MILP exacto en lugar de algoritmos evolutivos, perfil persistido solo en cuentas creadas por el titular e invitados sin persistencia, Lambda fuera de VPC, Iceberg escrito mediante SQL de Athena sin PyIceberg, validacion propia en Polars en lugar de Glue Data Quality, empaquetado ZIP sin ECR por defecto, minimo CloudWatch, sin dominio personalizado, cuota global diaria en lugar de bloqueo por IP, cache por cubetas con hash y TTL, alcance por persona, trigger validado antes del solver, formulas antropometricas versionadas, regla robusta de atipicos en Silver, mapeo mayorista explicito, micronutrientes por edad y sexo, alternativas por MGA, historia de precios en DynamoDB, planificador chat-first con mosaico de objetivos, ranuras de intercambio, desglose calorico por producto y defensa contra inyeccion en capas.

Pendientes y decisiones abiertas que no deben resolverse de forma silenciosa:

- Revision nutricional formal de formulas, factores de actividad, proteina por edad y sexo (INS distingue 0.83 g/kg en adultos y 0.95 g/kg en ninos frente a pesos de referencia), topes de seguridad pediatricos (los actuales son valores de adulto), taxonomia de actividad frente a la tabla de energia CENAN-INS, porciones recomendadas por etapa, rangos de ranuras y fraccion de proteina para ranuras.
- Aplicacion del rendimiento de coccion: el catalogo lo carga como referencia, pero el solver y el validador de menu trabajan en gramos crudos comprados; la conversion a gramos cocidos en la narrativa queda pendiente.
- Composicion CENAN incompleta en algunos alimentos, excluidos del optimizador como composicion incompleta hasta completar una fila verificada.
- Factores de conversion por unidad o atado y pesos de presentaciones pendientes de verificacion contra etiquetas y fichas de proveedor en F0.
- Registro canonico de EAN o SKU pendiente; la resolucion de entidades usa diccionario de alias y coincidencia difusa, y los no resueltos van a cuarentena como cola de revision.
- Politica de presupuesto para los objetivos de minimizar carbohidrato o minimizar grasa, que hoy no exigen presupuesto y pueden inflar el costo de la canasta.
- Exclusion de alimentos cotizados por litro del solver en gramos mientras no exista un factor de densidad validado.
- Verificacion en AWS de acceso y precio de DeepSeek V3.2, costo y cobertura en espanol de Bedrock Guardrails, campos reales de uso de tokens, condiciones de free tier de Amplify y cifras del presupuesto.
- Confirmacion legal de terminos de redistribucion de las tablas CENAN/INS y revision de terminos de uso y archivos de rastreadores de las fuentes.
- Automatizacion futura del mantenimiento OPTIMIZE y VACUUM de Iceberg cuando el volumen lo justifique.
- Migracion futura a optimizacion multiobjetivo lexicografica o epsilon y a modelo a nivel de receta, fuera del MVP.

## Documentacion de referencia

- Architecture.md: fuente de verdad de alcance, arquitectura, fases, pruebas y ADR.
- AGENTS.md: reglas de trabajo, decisiones tecnicas fijas, claves DynamoDB, reglas del optimizador y de IA generativa, privacidad, controles de costos y criterios de terminado.
- mistakes.md: errores vigentes identificados en auditorias sobre main.
- docs/frontend_especificacion.md y docs/plan_frontend_evolucion.md: especificacion de construccion y decisiones del frontend.
- docs/despliegue_f0.md: runbook de despliegue en AWS dev, verificaciones y rollback.
- docs/bitacora.md: registro cronologico de corridas, decisiones y resultados.
- docs/diagnostico_intercambio.md: diagnostico de ranuras y candidatos de intercambio.
- docs/fuentes_legal.md: revision legal y de rastreadores por fuente.
- data/seguridad_config.json y data/catalogo_nutricional.json: configuracion nutricional y catalogo versionados.

## Aviso

Esta plataforma es una herramienta de orientacion nutricional y de precios; no constituye asesoramiento medico. Embarazo, lactancia y condiciones medicas quedan fuera de alcance y se rechazan con el aviso correspondiente.
