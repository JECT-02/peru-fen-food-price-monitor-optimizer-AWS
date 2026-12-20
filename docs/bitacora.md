# Bitácora

Registro de corridas y decisiones de la rama `ingesta-local`.

## Decisión: histórico mayorista de 6 meses, carga única

Se decidió obtener de SISAP (endpoint `resumenes/filtrar`, modo diario) el histórico de los últimos 6 meses para los productos de la canasta, como **carga inicial única** (backfill). Después de esa carga, las corridas diarias solo ingieren el día en curso.

Motivo: el endpoint permite consultar cualquier fecha pasada, pero cada corrida diaria debe ser ligera (una consulta por producto × mercado, sin ventanas de fechas amplias). Un backfill de 6 meses consultado repetidamente golpearía la fuente sin necesidad. La verificación de saltos >300% del plan de datos requiere ese histórico para calibrar los umbrales desde el primer día.


## Formato

Cada entrada: fecha, qué se ejecutó, resultados y decisiones. Los commits son atómicos y la bitácora se actualiza en cada corrida relevante.

## 2026-12-19. Pruebas de conectividad iniciales

- Plaza Vea, Wong y Metro confirmados como VTEX (`fuentes_vtex.py`). Wong y Metro con dominios corregidos a `.pe` tras verificar que `.com.pe` rechaza conexión.
- Vivanda no responde como VTEX; fuera del alcance hasta validar ruta.
- MIDAGRI: boletín diario de papa en PDF accesible vía CDN de gob.pe. Portal SISAP: consulta directa pendiente de ingeniería inversa.

## 2026-12-19. Primeras ingestas completas (`ingesta_local.py`, pre-refactor)

- 43 productos × 3 tiendas, 129 consultas: 114 precios, 15 fallos.
- Causa de los fallos: espacios codificados como `+` (HTTP 400 en VTEX). Corregido con `%20`.
- Auditoría detectó matches falsos por falta de filtro de categoría (zapatera para "ajo", frascos para "azúcar", mango para escobas, panetón para "pan"). Corregido con filtro de categoría VTEX y 20 resultados por consulta.
- Resultado final: 43/43 productos con data en al menos una tienda; 126 precios en `producto_precio`; transform los 126 registros, 3 incompletos (lechugas y bonito sin peso ni unidad).

## 2026-12-19. Histórico de MIDAGRI: verificado que es posible

Ingeniería inversa del portal SISAP v2.0 (`sistemas.midagri.gob.pe/sisap/portal2/mayorista/`):

- El endpoint AJAX real es `POST /sisap/portal2/mayorista/resumenes/filtrar` (descubierto en el JavaScript del portal, no mediante supuestos).
- Payload requerido: campos ocultos del formulario (`variables`, `procedencias`, `productosHidden`, `productoHidden`, `periodicidad`, `fecha`, `anios`, `meses`, `semanas`, `__ajax_carga_final=consulta`) más `productos[]=0104` (papa).
- Consulta diaria verificada: devuelve tabla HTML con precio por variedad (Papa Amarilla, Blanca, Canchan, Color, Huamantanga, Huayro, Negra Andina, Peruanita, Unica, Yungay) para el mercado seleccionado (15011501, Gran Mercado Mayorista de Lima).
- Consulta mensual verificada: acepta `periodicidad=mensual` con `anios[]` y `meses[]`, lo que confirma acceso a series históricas mayoristas.
- Pendiente: parser de la tabla HTML de respuesta e integración como segunda fuente en la ingesta. Los boletines PDF diarios de gob.pe quedan como ruta alternativa ya probada.

Conclusión: el histórico de precios mayoristas de la canasta completa (43 productos) está disponible en el mismo endpoint, tanto diario como mensual. El aumento drástico de precios (papa) es observado por la serie diaria de MIDAGRI.

## Alternativa para histórico minorista

VTEX expone solo el precio vigente por consulta; no hay serie histórica pública. El histórico minorista se construirá con las corridas diarias propias. Para histórico mensual de referencia existe el boletín de precios del INEI (canasta del IPC de Lima).
