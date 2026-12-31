# Especificacion del frontend (dashboard, planificador chat-first, componentes)

Estado: implementado en la rama `f4/frontend`. Complemento de
`docs/plan_frontend_evolucion.md` (decisiones y ramas) con la especificación
de construcción: estructura de archivos, tokens, componentes por vista,
contratos de datos y estados.

## 1. Estructura de archivos

```
frontend/
  app/
    layout.tsx            shell comun: header, nav, footer con disclaimer
    page.tsx              landing = dashboard de precios (redirige desde /)
    dashboard/page.tsx    dashboard de precios (vista completa)
    planificador/page.tsx planificador chat-first
    css/tokens.css        variables de diseño
    css/global.css        reset minimo + layout base + componentes de token
  components/
    TablaPrecios.tsx      tabla ordenable con clic por fila
    GraficoEvolucion.tsx  SVG linea + barras con toggle Dia/Mes/Anio
    MosaicoObjetivos.tsx  5 tarjetas de objetivos clasicos
    Chat.tsx              panel de conversacion (estado en memoria)
    Confirmacion.tsx      tarjeta unificada pre-optimizacion
    CanastaVista.tsx      lista de compras con kcal y rango de gasto
    MenuSemanal.tsx       calendario dia x comidas desde el JSON del solver
    Alternativas.tsx      tarjetas comparables de las K canastas
    AvisoDatos.tsx        edad de datos / estado vacio / disclaimer
```

Export estatico: nada de rutas dinamicas de servidor; todo estado en el
cliente (React state), datos por fetch a la API.

## 2. Tokens de diseño (css/tokens.css)

```
:root {
  /* color: neutro con acento unico */
  --c-fondo: #f7f7f5;        --c-superficie: #ffffff;
  --c-texto: #1f2933;        --c-texto-suave: #52606d;
  --c-borde: #e4e7eb;        --c-acento: #0b7285;      /* teal */
  --c-alza: #c92a2a;         --c-baja: #2b8a3e;
  --c-aviso: #e8590c;        --c-error: #c92a2a;
  /* espaciado (mobile-first) */
  --esp-1: 4px;  --esp-2: 8px;  --esp-3: 16px; --esp-4: 24px; --esp-5: 32px;
  /* tipografia: system stack, escala 1.25 */
  --t-xs: .75rem; --t-s: .875rem; --t-m: 1rem; --t-l: 1.25rem; --t-xl: 1.563rem;
  /* misc */
  --radio: 8px; --sombra: 0 1px 2px rgba(31,41,51,.08);
}
```

Sin librerias: solo `layout.tsx` importa `tokens.css` + `global.css`. Nada de
Tailwind ni componentes externos.

## 3. Flujo de pantallas y navegacion

```
Dashboard (/)  --CTA "Armar mi plan"-->  Planificador (/planificador)
Planificador --enlace--> Dashboard (ver precios)
```

Header: nombre del producto + dos enlaces (Precios, Planificador). Footer
persistente con el disclaimer en todas las vistas.

## 4. Dashboard (vista completa)

- Fila superior: aviso de edad de datos (`AvisoDatos`) + toggle de granularidad
  Dia/Mes/Anio (grupo de botones, aria-pressed).
- Cuerpo en dos columnas (apiladas en mobile): tabla a la izquierda, grafico a
  la derecha (Power BI style).
- Tabla: producto, min, max, mediana, cambio 7d (%) con color alza/baja,
  tienda del minimo. Orden default: |cambio 7d| desc. Clic en fila = fila
  seleccionada (fondo token acento suave) y el grafico reacciona. Busqueda por
  nombre encima de la tabla. Muestra 10 productos por pagina con botones de
  10 anteriores y 10 siguientes; el contador indica pagina y rango.
- Grafico: linea de precio minimo + barras min-max por dia; eje Y en soles;
  tooltips nativos (`<title>` por punto); eje X con fechas segun granularidad.
  Ignora valores no positivos, amplia el margen vertical (18 % del rango o 8 %
  del minimo) para que el minimo no quede sobre el eje X y muestra un resumen
  de minimo, maximo y ultimo minimo. Si la serie cubre menos del rango pedido:
  banda "datos desde {fecha}".
- Estados: skeleton mientras carga; vacio con explicacion de horarios de
  ingesta; error con boton reintentar.

Contrato: `GET /precios` (tabla) y `GET /historia?alimento=&dias=` (grafico).

## 5. Planificador

Paso 0. Mosaico de objetivos (6 tarjetas): titulo, descripcion de una linea y
el efecto ("bajara el costo manteniendo toda la nutricion", "subira la
proteina a X g/kg...", "deficit seguro de 10 % y maximo 15 %"). Permite
seleccionar varios objetivos a la vez con botones `aria-pressed`; el boton de
revision se desactiva si no hay ninguno. En mobile: grid de 2 columnas.

Paso 0. Cuenta (tarjeta superior): por defecto el planificador abre en modo
invitado, sin pedir nombre ni apellido, con aviso de limite de 5 mensajes por
dispositivo. Si el usuario tiene cuenta creada por el administrador, puede
iniciar sesion con correo y contrasena contra Cognito (`USER_PASSWORD_AUTH`),
lo que habilita el perfil guardado y el historial de planes. El token vive en
`sessionStorage`; la conversacion nunca se persiste.

Paso 0a. "Mis datos" (plegable opcional): solo edad, sexo, peso, estatura y
actividad (5 campos). Alergias y exclusiones quedan dentro de una seccion
opcional desplegable. Los objetivos se eligen solo en el mosaico (sin
casillas duplicadas); no pide presupuesto, embarazo, lactancia ni condiciones
medicas. Salida: misma tarjeta de confirmacion.

Chat (siempre visible): burbujas user/assistant, compositor redondeado estilo
ChatGPT/Gemini con textarea que crece hacia abajo (hasta 200 px), envio
optimista del mensaje del usuario con puntos animados mientras responde el
asistente y limite de turnos mostrado sutilmente para invitados (turnos
usados). El mensaje vacio indica que el asistente ya recibe los datos del
formulario y solo hay que escribir para ajustar algo. Las cuentas no tienen
limite de turnos. `contexto_plan` viaja en cada request mientras exista plan
activo y `contexto_borrador` lleva el trigger actual del formulario para que
el asistente no repita preguntas. Las respuestas son compactas por diseño del
prompt; el frontend no agrega texto. Si hay un plan activo y el chat devuelve una preferencia nueva, el frontend re-narra el menu del plan con `nota_redaccion` actualizada y lo muestra; si el chat devuelve un trigger modificado, vuelve a solicitar el plan completo y actualiza el resultado sin pedir confirmacion manual. En escritorio el chat y el resultado se muestran en dos columnas de la misma altura; el menu semanal muestra un dia a la vez con un mosaico de dias debajo.

Cuenta e historial: `GET/PUT /cuenta/perfil` guarda persona, alergias,
exclusiones, dias, nota de menu y nombre visible opcional; `GET /cuenta/planes`
lista los resumenes de planes generados y `GET /cuenta/planes?plan_id=...`
devuelve el plan guardado con su menu, nota y trigger para abrirlo desde el
boton `Ver plan`; los planes antiguos sin snapshot muestran `Solo resumen`. El perfil se guarda al obtener una
revision valida o al optimizar y se carga al iniciar sesion; el formulario y
el contexto `contexto_borrador` del chat lo reutilizan para no volver a pedir
peso, edad, estatura, actividad, alergias ni exclusiones. Las rutas de cuenta
usan `Authorization: Bearer <idToken>` y se llaman solo con sesion activa; los
invitados usan las rutas publicas con `alpha_code`. La conversacion y los
request bodies no se guardan en ningun caso.

Pantalla de confirmacion unificada (chat y mosaico y formulario):
- Persona (edad, sexo, peso, estatura con un decimal, actividad), objetivos
  seleccionados, metas del objetivo que exige el optimizador primero (por
  ejemplo `Proteina >= 130 g/dia`) y luego requerimientos diarios de
  referencia solo para los nutrientes sin meta del objetivo. Si un nutriente
  tiene meta, su valor base no se muestra porque la meta lo reemplaza. Incluye
  clamps si los hay y campo de indicaciones de menu (500 chars) que viaja con
  prioridad alta al redactor.
- Botones: "Optimizar" (primario) y "Volver" (editar datos).

Resultado con pestañas: **Canasta** / **Menú** / **Alternativas**.
- Canasta: lista con gramos en crudo (peso comprado antes de cocinar), tienda,
  precio por kg, costo y kcal por alimento (del `kcal_aporte` del solver),
  rango de gasto semanal, excluidos, aviso de edad de datos. La cabecera de
  gramos indica `crudo` y el
  aporte nutricional usa la composicion del alimento en crudo y su parte
  comestible.
- Menu semanal: para cada dia del `menu.dias`, sus comidas con ingredientes y
  gramos en crudo (etiquetados `g (crudo)`), y en la misma linea el precio por
  kg, el costo de la porcion diaria y la tienda del precio minimo registrado;
  los pasos indican pesar en crudo antes de cocinar. Muestra la indicacion de
  menu aplicada. Si el plan vino sin narrativa, mostrar las recetas sugeridas
  y el boton "Reintentar narrativa".
- Alternativas: tarjetas por alternativa con costo, nº alimentos y las
  diferencias clave vs la elegida (lista corta de alimentos que entran/salen);
  boton "Usar esta canasta" que llama `/planes` con `narrar_alternativa`.
- Aviso persistente de datos viejos si `aviso_datos` viene en el plan.

## 6. Accesibilidad y mobile

- Tablas semanticas con `<th>` scope; grafico con tabla de datos alternativa
  oculta visualmente para lectores de pantalla.
- Chat con `aria-live=polite` en la lista de mensajes; labels en todos los
  inputs; errores de formulario anunciados tras la interaccion (guia
  modern-web-guidance: validacion despues de la interaccion).
- Breakpoints: una columna < 720px; dos columnas >= 720px; nada fijo en px
  salvo radios/sombras; textos con escala relativa.

## 7. Reglas no negociables (de AGENTS/Architecture)

- Todo dato visible sale del JSON del solver o de la API; nunca del texto del
  LLM salvo el campo `mensaje` del chat.
- Sin persistencia para invitados: solo el identificador anonimo de dispositivo
  vive en `localStorage` para el cupo; el estado del chat vive en React state y
  viaja por request. Para cuentas, el token vive en `sessionStorage` y la API
  persiste perfil e historial bajo el sujeto autenticado (Ley 29733); la
  conversacion nunca se persiste.
- Disclaimer persistente en el footer de todas las vistas.
- Sin librerias de UI ni graficos: tokens + CSS propio + SVG propio.
