# Bitácora de decisiones del transform

Documento historico de la etapa local con SQL Server; no describe el lakehouse AWS vigente (ver `Architecture.md` 3). Se conserva por trazabilidad de criterios de presentaciones.

## 1. Tres capas de datos (crudo → extraído → normalizado)

La respuesta cruda del API vive en `consulta_bronze`, el dato extraído en `producto_precio` y el dato normalizado en `producto_precio_neto`. Motivo: si una regla de transform cambia o tiene un error, se reprocesa desde las capas anteriores sin volver a consultar las tiendas. Re-consultar golpea la fuente y arriesga bloqueos.

## 2. Deduplicación conservando la última corrida

La clave es producto + tienda + nombre de producto; se conserva la fila más reciente y las anteriores se marcan duplicado y no se insertan en la tabla normalizada. Motivo: `producto_precio_neto` representa el estado vigente por tienda, mientras que el historial completo queda intacto en `producto_precio` (y su raw en Bronze) para análisis de variaciones.

## 3. El peso solo se toma del texto explícito

`clasificar()` extrae peso y unidades únicamente de patrones literales del texto del producto (kg, g, L, ml, "x kg", "docena", "Paquete 6un", "30un", "atado"). Motivo: regla del proyecto — nunca asumir peso por unidad. Un registro sin patrones se marca `indefinido`/`incompleto` en vez de inventar un peso; su resolución posterior es tarea del catálogo de factores de conversión.

## 4. Orden de reglas de clasificación

1. Granel ("x kg") antes que peso fijo: "x kg" significa venta a granel por kilo, no un bulto de 1 kg.
2. Peso (kg → g, L → ml) es la regla dominante: si hay peso, el precio por kg/L siempre es calculable.
3. Multipack ("Paquete 6un") multiplica el peso del envase, porque el precio listado es del paquete completo.
4. Docena antes que conteo genérico: 12 unidades con nombre propio.
5. Atado sin peso: no se calcula precio por kg.
6. Si nada aplica: `indefinido`.

## 5. Estados del dato

`valido` (precio y presentación interpretable), `incompleto` (precio correcto pero sin peso ni unidades; el dato es útil por unidad de venta, no por kg), `descartado` (sin precio o sin nombre; vacío). Motivo: conservar la evidencia de lo incompleto permite dimensionar la cobertura real y priorizar el catálogo de factores.

## 6. Conversiones de unidad

Gramos → kg (÷1000) y ml → L (÷1000) para que la columna base sea homogénea. Motivo: los precios por kg/L de distintas presentaciones deben ser comparables entre tiendas y en el tiempo.

## 7. Precio normal y promocional separados

`precio_actual` y `precio_normal` se mantienen en columnas separadas desde la extracción. Motivo: el optimizador debe usar el precio efectivo vigente, y el análisis de variaciones debe distinguir una promoción de un cambio de precio real.
