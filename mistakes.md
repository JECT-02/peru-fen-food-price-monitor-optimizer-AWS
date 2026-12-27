# Problemas entre la implementación real y el plan

Alcance: código, datos e infraestructura de `main` en el commit `1812d85`, comparados contra `Architecture.md` y `AGENTS.md`. Los puntos de este documento se corrigieron en la rama `fix/discrepancias-plan`.

## 1. Bloqueantes

1. `src/api_planes.py` no importa `hashlib` y lo usa en la línea 271 (`nota_hash`). `POST /planes` falla con `NameError` en la primera solicitud de plan.

2. `src/api_planes.py` usa `recetas` en las líneas 348 y 353 dentro de `plan()`, pero no la define en esa función. `recetas` solo se define en `renarrar_alternativa()`. Después de corregir `hashlib`, la generación de plan falla con `NameError` antes de redactar el menú y antes de guardar la caché.

3. `src/scraper_sisap.py` importa solo `construir_cuerpo` de `src.sisap_core` (línea 12) y llama a `parsear_tabla` en la línea 91. El scraper falla con `NameError` en la primera respuesta HTTP 200 con tabla.

4. `scripts/build_zips.py` no empaqueta módulos que los handlers importan:
   - `planes` no incluye `guardrails.py`, pero `api_planes.py` y `chat_intake.py` lo importan.
   - `chat` no incluye `guardrails.py`, pero `chat_intake.py` lo importa.
   - `silver` no incluye `presentaciones.py`, pero `silver_lambda.py` lo importa.
   Los ZIP en `dist/` están desactualizados: tampoco contienen esos módulos y no coinciden con `MODULOS` (por ejemplo, `planes.zip` no tiene `guardrails.py` y `silver.zip` no tiene `presentaciones.py`). Los Lambdas fallan con `ImportError` al iniciar.

## 2. Altos

5. `src/validador_trigger.py`: `float(presupuesto)` en la validación de objetivos de maximización está fuera de `try`. Un presupuesto no numérico (por ejemplo `"abc"`) produce `ValueError` y error 500, en lugar de un rechazo con motivo.

6. `src/validador_trigger.py`: `validar_metas()` llama a `bruta.get(...)` sin comprobar que cada elemento de `metas` sea un diccionario. Un elemento no dict produce `AttributeError` y error 500.

7. `src/validador_trigger.py`: si `alergias` o `exclusiones` llegan como texto en vez de lista, la iteración recorre caracteres. Un valor `"mani"` se convierte en `["m", "a", "n", "i"]` y excluye alimentos por letras sueltas.

8. `src/validador_trigger.py`: `clamps_de_meta()` aplica a proteína el mismo tratamiento para `>=` y para `<=`. Con operador `<=`, un valor bajo el basal 0.8 g/kg se eleva a 0.8 (sube un techo en vez de respetarlo). La dirección correcta para un techo es limitar hacia abajo.

9. `src/silver_lambda.py`: `marcar_atipicos()` agrupa por `producto_encontrado`, que en VTEX es el título del producto encontrado. Cada grupo suele tener una o dos muestras, por debajo de `MIN_MUESTRAS_ATIPICO` (5), así que la regla de outliers casi nunca se activa en datos reales. Además no hay ventana móvil temporal: calcula IQR sobre el lote del archivo actual. El plan exige outlier robusto por producto sobre ventana móvil.

10. `src/silver_lambda.py`: `registrar_freshness()` se llama siempre, aunque todos los registros vayan a cuarentena o no haya válidos. Una fuente sin datos útiles puede quedar marcada como fresca en `META#freshness#`.

11. `src/silver_lambda.py`: `normalizar_vtex()` recibe el parámetro `cuerpo` y no lo usa.

## 3. Medios

12. Caché con valores sin bucket: `src/cache_planes.py` arma la clave con requerimientos y metas redondeados a bucket de 7 %, pero `src/api_planes.py` resuelve el solver con los requerimientos y metas exactos. `AGENTS.md` y `Architecture.md` exigen que el solver corra con el valor del bucket. Dos personas en el mismo bucket pueden recibir un plan que no cumple los requerimientos de una de ellas. El test de caché exigido en el plan no lo cubre.

13. Alergias sin bucket: `token_alergias()` hashea cada alergia exacta y ordenada. `Architecture.md` dice que las alergias se agregan en buckets. Dos alergias parecidas generan claves distintas y reducen el acierto de caché.

14. Nombre de campo TTL: `Architecture.md` indica filtrar por `expires_at` en la lectura. El código escribe y lee `expira_en` (`cache_planes.py`, `api_planes.py`, `quota.py`, `silver_lambda.py`). Discrepancia de contrato.

15. `src/api_planes.py`: `_listar_precios()` hace `scan()` sin paginación. DynamoDB devuelve hasta 1 MB por página; con más datos el dashboard recibe una lista incompleta. Falta usar `LastEvaluatedKey`.

16. `src/api_planes.py`: `int(cuerpo.get("narrar_alternativa", 0) or 0)` no está protegido. Un valor no numérico produce `ValueError` y error 500.

17. `src/api_planes.py`: importa `validar_entrada_chat` y `validar_salida_mensaje` de `src.guardrails` y no los usa. Solo valida la nota con `validar_nota_redaccion`. La capa determinista de entrada y salida no se aplica en `/planes` completo, aunque el plan la presenta como integrada.

18. `src/chat_intake.py`: `MAX_TURNOS = 12` y `MAX_MENSAJES_EN_ESTADO = 10`. El servidor acepta 12 mensajes y devuelve solo los últimos 10; el estado recortado pierde turnos que el límite todavía permite. El plan fija límites coherentes (1000 caracteres por mensaje y 10 mensajes de estado).

19. `frontend/app/page.tsx`: el chat acumula mensajes en el cliente y no usa `datos.estado` que devuelve el servidor. El recorte del servidor no se refleja en el cliente; el cliente puede reenviar más mensajes de los que el servidor conserva.

20. `frontend/app/page.tsx`: no envía `version_precios` en `/planes`. `api_planes.py` usa `date.today()` como versión. La clave de caché no cambia cuando cambian los precios ingeridos el mismo día, y `date.today()` es la fecha local, no la fecha UTC del pipeline.

21. `frontend/app/page.tsx`: el operador de la meta se infiere con `objetivo.startsWith("max") ? ">=" : "<="`. Si la lista blanca de objetivos cambia, el operador puede quedar incorrecto sin señal.

22. `src/presentaciones.py`: no normaliza multiplicadores como "2 x 500 g" o "3 x 1 L". `extraer_peso()` toma el primer peso encontrado y `extraer_paquete()` solo reconoce "paquete/pack x N un". El precio por kg o L queda subestimado.

23. `src/dynamodb_loader.py`: lee solo la primera página de `get_query_results`. No usa `NextToken`. Si Gold devuelve más filas que una página de Athena, faltan precios en DynamoDB.

24. `AGENTS.md` indica "Current phase: F0", pero el repositorio ya tiene código y recursos de F1 a F4 (solver, pipeline, chat, frontend, guardrails). El estado de fase del documento no refleja el avance real.

## 4. Menores y legado

25. `src/auditoria.py` y `src/transform.py` son scripts locales de SQL Server (`pyodbc`) sin relación con el pipeline AWS. `auditoria.py` accede a `fila.nombre_canonico` sobre filas de `fetchall()`, que son tuplas en pyodbc; falla al acceder por atributo. `transform.py` reemplaza el contenido de `producto_precio_neto` en cada corrida.

26. Importaciones sin uso detectadas con pyflakes: `os`, `validar_entrada_chat`, `validar_salida_mensaje` en `api_planes.py`; `json` en `catalogo_loader.py`; `validar_nota_redaccion` en `chat_intake.py`; `pyodbc` en `db.py`; `date` en `eda.py`; `datetime` en `transform.py`.

27. `tests/test_api_planes.py` y `tests/test_renarrar.py` no llaman a `plan()`. Por eso los bloqueantes 1 y 2 no aparecen en la suite. Tampoco hay test que verifique el contenido de los ZIP de `dist/` ni la lista `MODULOS` de `scripts/build_zips.py`.

28. `tests/test_silver_validacion.py` no cubre el caso de todos los registros en cuarentena con `registrar_freshness()`, ni una ventana con varios archivos para outliers.

## 5. Verificado sin problema

- Suite actual: `python -m pytest -q` da 184 passed.
- `sql/silver_merge.sql` y `sql/gold.sql` filtran `disponible = true`; el problema de disponibilidad del `mistakes.md` anterior ya está corregido.
- `package-lock.json` existe en `frontend/`.
- El `mistakes.md` anterior estaba desactualizado en varios puntos (por ejemplo, imports de scrapers, paquetes de chat y planes, lockfile). Este documento refleja el estado actual del commit `1812d85`.
