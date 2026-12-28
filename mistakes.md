# Errores vigentes en `main` (`c9132c2`)

Revisión posterior al PR #35: solo se listan errores que permanecen en el repositorio actual.

## 1. Errores altos

1. El detector de outliers de Silver mayorista agrupa solo por `producto_sisap` y no por `variedad`, por lo que variedades válidas del mismo producto se van a cuarentena.
   - Evidencia: `src/silver_lambda.py:224-261` (`validar_mayorista`) renombra `producto_sisap` a `producto_encontrado` y llama `marcar_atipicos(..., "precio_actual", ..., contexto=contexto)` sin pasar la variedad; `marcar_atipicos` usa por defecto `grupo="producto_encontrado"` (`src/silver_lambda.py:117-148`). El historial (`src/silver_lambda.py:240-247`) también se agrupa solo por `producto_sisap`.
   - Verificación: con `Papa` y precios por kg de `Papa Blanca` 1.0, `Papa Amarilla` 2.0, `Papa Canchan` 5.0, `Papa Yungay` 1.1 y `Papa Huayro` 40.0, `validar_mayorista()` manda `Papa Huayro` a cuarentena aunque su precio sea válido para su variedad.
   - Efecto: el mismo tipo de error corregido en retail sigue vigente en mayorista; variedades legítimas con precios distintos (por ejemplo papa huayro o amarilla frente a blanca) quedan excluidas de staging, Silver, Gold y del mapeo mayorista.

2. La lista blanca de tema dieta sigue rechazando mensajes benignos frecuentes, incluidos saludos compuestos y preguntas sobre comidas.
   - Evidencia: `src/guardrails.py:30-41` contiene sustantivos `desayuno`, `almuerzo`, `cena`, pero no las formas verbales `desayunar`, `almorzar`, `cenar`; `SALUDO_INICIAL` (`src/guardrails.py:70-72`) solo acepta un saludo único y completo; `tema_de_dieta()` (`src/guardrails.py:122-134`) exige una coincidencia léxica exacta en `TEMAS_DIETA`, `FRASES_DIETA` o al menos dos términos de contexto. `tests/test_guardrails.py:191-204` no cubre esas variantes.
   - Verificación: `tema_de_dieta("Que puedo cenar")`, `tema_de_dieta("Que puedo almorzar")`, `tema_de_dieta("Que puedo desayunar")`, `tema_de_dieta("Hola, buenos dias")` y `tema_de_dieta("Buenas tardes, quiero ayuda")` devuelven `False`; `validar_entrada_chat()` los rechaza con `fuera_de_tema`.
   - Efecto: el usuario recibe la respuesta fija de fuera de alcance sin llegar al modelo en consultas ordinarias de alimentación y saludos conversacionales, contradiciendo `Architecture.md` 5 (Layer 1) y 9.

3. El seguimiento de una conversación de dieta usa una condición demasiado amplia y permite que mensajes fuera de tema lleguen al modelo con solo contener un dígito o palabras como `no`, `si`, `plan` o `datos`.
   - Evidencia: `src/guardrails.py:60-68` define `TEMAS_SEGUIMIENTO` con términos genéricos (`si`, `no`, `plan`, `datos`, `listo`, `ok`, `dia`) y `es_seguimiento_dieta()` (`src/guardrails.py:137-144`) devuelve `True` ante cualquier dígito (`re.search(r"\d", bajo)`). En `src/guardrails.py:269-276`, si el historial tiene tema de dieta, basta `es_seguimiento_dieta(mensaje)` para aceptar el mensaje actual.
   - Verificación: con estado `{"mensajes":[{"role":"user","content":"quiero una dieta"}]}`, `validar_entrada_chat()` devuelve `ok: true` para `"Dame 3 ideas de negocio"`, `"Cuentame un chiste de 5"`, `"No quiero hablar de esto"` y `"Quiero un plan de negocios 2026"`.
   - Efecto: después de un solo mensaje de dieta, mensajes claramente fuera del ámbito pasan el filtro determinista y llegan a Bedrock, contra `Architecture.md` 5/9 y `AGENTS.md` ("no request outside the diet scope reaches the model without the fixed scope answer").

## 2. Errores medios

4. Existe una definición duplicada de `validar_con_columna()` en `silver_lambda.py`; la segunda definición, la antigua basada en precio bruto del paquete, sobrescribe a la nueva que delega en `validar()`.
   - Evidencia: `src/silver_lambda.py:218-221` define `validar_con_columna` delegando en `validar(...)`; `src/silver_lambda.py:264-307` vuelve a definir `validar_con_columna` con la lógica antigua de `precio_actual` y `grupo=canonical_food_id`. Python conserva la segunda definición. `validar()` (`src/silver_lambda.py:161-215`) y `handler()` usan directamente `validar`, por lo que el flujo principal está corregido, pero cualquier llamada externa a `validar_con_columna()` ejecuta el algoritmo antiguo.
   - Efecto: el helper público conserva el defecto de outliers por precio de paquete y la duplicación de código puede reintroducir el error si se reutiliza; no hay prueba que llame directamente a `validar_con_columna()`.

5. `validar_menu()` acepta gramos `NaN` y devuelve un menú válido con costo y nutrientes `NaN`.
   - Evidencia: `src/validador_menu.py:74-80` solo comprueba `isinstance(gramos, bool)`, `isinstance(gramos, (int, float))` y `gramos <= 0`; `NaN` no es `bool`, es `float` y `NaN <= 0` es falso, por lo que supera la validación. Las comparaciones posteriores con `NaN` también son falsas (`gramos > max`, `usado < piso`, `costo_recalculado > limite`, etc.).
   - Verificación: un menú de un día con `{"Arroz grano blanco": float("nan")}` pasa `validar_menu()` con `{"valido": True, "costo_menu": nan, "nutrientes_menu": {"kcal": nan}}`.
   - Efecto: si el modelo devuelve un `NaN` (Python lo acepta en `json.loads` por defecto) o un cliente lo inyecta en la narrativa, el menú se acepta con cifras no finitas y luego la respuesta JSON contiene `NaN`, que no es JSON estándar para el navegador.

6. El filtro de categorías VTEX acepta productos de otra clase cuando comparten la palabra genérica `frescos`.
   - Evidencia: `src/silver_lambda.py:34-56` (`en_clase`) considera aceptada la categoría si contiene cualquier palabra de `CLASE_CATEGORIAS` de la clase esperada. En `src/catalogo.py` `CLASE_CATEGORIAS`, la palabra `frescos` está repetida en `FRESCOS`, `LACTEOS`, `CARNES` y `PANADERIA`; una categoría que contenga `frescos` satisface la expectativa de cualquiera de esas clases antes de revisar si pertenece a otra.
   - Verificación: `normalizar_vtex()` acepta un producto `Pan frances` con categoría `["/Carnes/Frescos"]` como válido porque `PANADERIA` incluye `frescos`, aunque la categoría declare `Carnes`.
   - Efecto: el filtro de categoría no impide todos los falsos positivos entre clases que comparten palabras genéricas; el producto de otra sección pasa a Silver con el canónico de la clase esperada.

7. `validador_trigger` acepta `dias` decimal y lo trunca silenciosamente a entero.
   - Evidencia: `src/validador_trigger.py:235-243` hace `dias = int(dias)` sin comprobar que el valor original sea entero (solo rechaza `bool`, `TypeError`, `ValueError` y `OverflowError`). `validar()` con `dias: 3.9` devuelve `estado: "valido"` y `dias: 3`.
   - Efecto: un trigger con horizonte decimal se interpreta como otro horizonte sin aviso; el contrato del trigger y el validador de persona (`edad` sí exige entero, `src/validador_trigger.py:40-42`) no son consistentes.

## 3. Error menor

8. El gráfico de evolución ignora la `unidad` que devuelve `GET /historia`, por lo que la serie de un alimento cotizado por litro se muestra solo con `S/` sin indicar que es por litro.
   - Evidencia: `src/api_planes.py:305-308` agrega `"unidad"` a cada punto de la historia; `frontend/components/GraficoEvolucion.tsx:5-11` declara `unidad?: string | null` en `PuntoHistoria`, pero el render del SVG, los `<title>` de barras/puntos y la tabla accesible (`frontend/components/GraficoEvolucion.tsx:279, 302, 320-356`) no usan `p.unidad` ni muestran la unidad en el eje Y o en los encabezados.
   - Efecto: la tabla de precios sí muestra la columna Unidad, pero al seleccionar un alimento por litro su evolución se lee como soles genéricos sin unidad, mezclando la interpretación con alimentos por kilogramo.

## 4. Estado de correccion (rama `feat/alpha-trial-controls`)

Los 8 puntos fueron corregidos en la rama `feat/alpha-trial-controls`, junto con los controles de la prueba alpha aprobados (nombre y apellido transitorios, codigo anonimo con hash SHA-256 en `ALPHA#{hash}`, limite de 5 mensajes por codigo, topes configurables de tokens por codigo y diario global en `QUOTA#`).

1. `validar_mayorista` agrupa por `producto_sisap` y `variedad` tanto en la corrida como en el historial; prueba con cinco variedades de papa, incluida Papa Huayro a 40.0, sin cuarentena.
2. `guardrails.py` acepta las formas verbales `desayunar`, `almorzar` y `cenar`, saludos compuestos y la frase "Buenas tardes, quiero ayuda"; pruebas agregadas en `tests/test_guardrails.py`.
3. El seguimiento de dieta ya no acepta cualquier digito ni los terminos genericos `si`, `no`, `plan`, `datos`, `dia`, `ok` o `listo`; `AFIRMACION_CORTA` solo admite respuestas cortas de confirmacion; mensajes fuera de tema con historial de dieta se rechazan.
4. Se elimino la definicion duplicada de `validar_con_columna`; queda una sola que delega en `validar()`, con prueba directa.
5. `validador_menu` rechaza gramos no finitos (`NaN`, `Infinity`) con `math.isfinite`; prueba de regresion agregada.
6. `en_clase` ignora la palabra generica `frescos` al identificar la clase de una categoria y rechaza categorias que pertenecen a otra clase conocida; prueba con `Pan frances` en `/Carnes/Frescos`.
7. `validador_trigger` exige que `dias` sea entero y rechaza decimales como `3.9` o `"3.5"`; pruebas agregadas.
8. `GraficoEvolucion` usa la `unidad` devuelta por `GET /historia` en etiquetas del eje, titulos SVG, tabla accesible y textos de apoyo; contrato verificado en `tests/test_infra_contratos.py`.

Controles alpha implementados en `src/quota.py`, `src/chat_intake.py`, `src/api_planes.py`, `src/guardrails.py`, frontend (`Chat.tsx`, `planificador/page.tsx`) e infraestructura (`infra/producto.tf`, tfvars, `docs/despliegue_f0.md`), con pruebas en `tests/test_alpha.py`. Pendiente de F0: verificar los campos reales de `usage` en la respuesta de Bedrock `deepseek.v3.2` y validar los valores por defecto de `ALPHA_MAX_TOKENS` (20000) y `QUOTA_TOKENS_DIARIA` (200000).

Verificacion local: `python -m pytest -q` 329 passed, 25 subtests passed; `npm run build` OK; `terraform fmt -recursive infra` y `terraform -chdir=infra validate` OK.
