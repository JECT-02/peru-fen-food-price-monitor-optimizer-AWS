# Plan del producto: dashboard de evolucion y planificador chat-first

Estado: implementado en la rama `f4/frontend`, que agrupa el backend de
soporte (historia de precios en DynamoDB, `GET /historia`, `contexto_plan`,
`solo_revision`, `reintentar_narrativa` y metas derivadas) y el frontend
(dashboard y planificador). Decisiones de diseño fijadas en este documento;
sin dependencias nuevas.
Especificacion de construccion (archivos, tokens, componentes, contratos,
estados y accesibilidad) en `docs/frontend_especificacion.md`.

## 1. Dashboard de evolucion de precios (estilo cotizacion de divisa)

Tabla ordenada por **mayor variacion de la ultima semana** (columna
`cambio_7d` de Gold, en porcentaje, valor absoluto para el orden). Al lado,
un grafico de la evolucion del producto seleccionado: linea de precio minimo
con barras de rango min-max por dia. Clic en una fila de la tabla actualiza
el grafico (interaccion tipo Power BI). Por defecto, el grafico muestra el
producto con mayor variacion.

Selector de granularidad con botones **Dia / Mes / Anio**: el activo manda
`dias=7/30/365` al endpoint de historia. Con la corrida de 7 dias de F0 solo
hay granularidad diaria; Mes y Anio se pueblan solos con la ingesta
acumulada (mostrar aviso de cobertura parcial si la serie es mas corta que
el rango pedido).

Decision de diseño: grafico **SVG propio sin librerias** (linea + barras con
etiquetas de fecha y precio, tooltips nativos con `<title>`). Razon: export
estatico Amplify, cero dependencias, control total del look, y el volumen
(max 365 puntos por producto) es trivial.

## 2. Historia de precios en DynamoDB (backend nuevo)

Hoy `PRICE#{alimento}` se sobrescribe cada dia: no existe serie historica.
Solucion: el cargador DynamoDB escribe ademas `HIST#{alimento}` con el
resultado diario de Gold (pk `HIST#{alimento}`, sort key `fecha`, valores
min/max/mediana y fuente; TTL 365 dias para acotar tamaño). La misma tabla
serving lo soporta (pk + fecha ya son la clave compuesta).

Endpoint nuevo `GET /historia?alimento=X&dias=N` (misma lambda `planes`):
query por `pk = HIST#X` con `fecha` entre hoy-N y hoy, ordenada; respuesta
`{alimento, dias, puntos: [{fecha, precio_min, precio_max, precio_mediana,
fuente}]}`. Cota de 365 dias.

## 3. Planificador chat-first con mosaico de objetivos

Un solo flujo guiado: **mosaico de objetivos clasicos arriba, chat siempre
visible debajo**. Nada de dos entradas competidoras: el formulario completo
de 8 objetivos queda como vista avanzada.

Mosaico (solo los usuales, sin inflar): **Ahorrar** (`min_costo`), **Mas
proteina** (`max_proteina` con meta sugerida 2.0 g/kg), **Mas hierro**
(`max_hierro` con meta igual a la RDA del grupo etario derivado), **Menos
calorias** (`min_calorias` con deficit seguro de 10 % y maximo 15 %, solo
adultos), **Menos carbohidratos** (`min_carbohidrato` con piso de seguridad),
**Menos grasa** (`min_grasa` con meta igual al requerimiento). El mosaico
permite seleccionar varios objetivos a la vez; el optimizador siempre
minimiza el costo y cada objetivo elegido se convierte en meta dura. Cada
mosaico arma el trigger con los defaults del cerebro — el validador clampa
todo a los rangos seguros — y salta directo a la pantalla de confirmacion
unificada (perfil, objetivos, metas derivadas, indicaciones de menu). No se
pide presupuesto semanal ni datos de embarazo, lactancia o condiciones
medicas. Los objetivos que exigen meta la obtienen del mosaico; el
formulario avanzado mantiene los 9 objetivos y permite hasta 14 dias.

Chat **siempre disponible**: responde **compacto** (maximo 3 oraciones, sin
relleno) y, cuando existe un plan activo, responde **solo con la dieta
recomendada para hoy** basandose en el resultado del cerebro y las
preguntas de seguimiento del usuario, ofreciendo **hasta 3 opciones
puntuales** de cambio. El request del chat llevara el plan activo como
contexto (`contexto_plan`: JSON del solver) y el borrador del formulario
como `contexto_borrador`, para no volver a pedir datos ya ingresados; ambos
viajan en el request y se descartan — coherente con la Ley 29733, sin
persistencia servidor.

Cambios de prompt en ambos roles: concision (las respuestas del intake y de
la narrativa se limitan a 3 oraciones y la lista de opciones a 3),
"responde la dieta de hoy del plan activo cuando exista", y prohibicion de
relleno. El envelope del chat es `{mensaje, trigger, preferencia}`; la
preferencia de preparacion se valida y viaja como `nota_redaccion` sin
persistirse. Los invitados usan el planificador sin nombre ni apellido y con
limite de mensajes por dispositivo; las cuentas creadas por el titular usan
Cognito, guardan perfil e historial de planes en DynamoDB y no tienen limite
por usuario. La conversacion nunca se guarda.

## 4. Estilo (decision tomada)

CSS propio con tokens de diseño en `:root` (colores, espaciado,
tipografia): sin librerias de UI ni Tailwind. Razon: export estatico en
Amplify sin pasos de build extra, bundle minimo, control total del look,
y la base de componentes es pequena (tabla, grafico, mosaico, chat, dos
vistas). Mobile-first (usuario de Lima en telefono). Accesibilidad y
formularios segun las guias de modern-web-guidance (validacion despues de
la interaccion, `aria-invalid` sincronizado, tablas semanticas).

## 5. Estados obligatorios

Loading con skeleton (solver ~1 s, narrativa mas), errores 5xx con
reintento, estado vacio del dashboard ("sin datos: la ingesta corre a las
05:00 y 21:00"), aviso de edad de datos, disclaimer persistente en el
footer de todas las vistas (Ley 29733, orientacion no medica).

## 6. Ramas y commits previstos

1. `f2/historia-precios`: loader escribe `HIST#`, endpoint `GET /historia`,
   docs (Architecture §3.5/§7, AGENTS keys), tests.
2. `f4/dashboard-evolucion`: tabla + SVG con toggle Dia/Mes/Anio y clic por
   fila, CSS tokens, dashboard rediseñado, tests no aplican a TS (build
   check).
3. `f4/chat-first`: mosaico, contexto de plan en el chat, prompts de
   concision, pantalla de confirmacion unificada, tests de API para el
   contexto.
