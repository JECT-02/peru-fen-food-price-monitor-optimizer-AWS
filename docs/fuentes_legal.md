# Revisión legal de fuentes: robots.txt y términos de uso

Revisión ejecutada antes de ingerir desde IPs de AWS (requisito del plan, Data Rules: control de tráfico). Verificación de robots.txt en vivo el 20/12/2026. La revisión formal de términos de uso completos queda como item abierto de F0.

## Resultado por fuente

| Fuente | robots.txt | Ruta usada por el scraper | Veredicto |
|---|---|---|---|
| Plaza Vea (`www.plazavea.com.pe`) | Bloquea `/checkout` y sitemaps de marcas; el resto permitido | `/api/catalog_system/pub/products/search` | Permitido |
| Wong (`www.wong.pe`) | Bloquea `/busca/*`, `/checkout/*`, `/account/*`, `/quick-view/*`, `/espiar/*`; permite categorías (`Allow: /c`) | `/api/catalog_system/pub/products/search` | Permitido |
| Metro (`www.metro.pe`) | Bloquea `/buscapagina/*`, `/quick-view/*`, `/checkout`, `/account`, `/login` | `/api/catalog_system/pub/products/search` | Permitido |
| Vivanda (`www.vivanda.com.pe`) | Bloquea `/api/` (solo `/api/sitemap/` permitido a AdsBot) | n/a en dominio público | Bloqueado |
| Vivanda (`vivanda.myvtex.com`) | **`Disallow: /` — bloquea todo el rastreo** | `/api/catalog_system/pub/products/search` | **Bloqueado** |
| SISAP (`sistemas.midagri.gob.pe`) | Sin robots.txt (404): sin restricciones declaradas | `/sisap/portal2/mayorista/resumenes/filtrar` | Permitido |

## Decisión sobre Vivanda

`vivanda.myvtex.com` declara `Disallow: /`. Respetar robots.txt es requisito del plan (control de tráfico) y la consulta a ese host viola la política declarada de la tienda. Por lo tanto:

- Vivanda queda **excluida** de la ingesta programada (configuración por defecto: `plazavea,wong,metro`).
- Los datos ya recolectados en pruebas locales se conservan como evidencia de viabilidad técnica, pero no alimentan el pipeline de AWS.
- Reincorporación: solo con autorización explícita de Vivanda o una ruta técnica distinta con robots favorable. Requiere decisión del usuario y registro en la bitácora.

## Términos de uso

- VTEX expone el endpoint `pub/products/search` como API pública de catálogo para integraciones; su uso con cabeceras realistas, lotes pequeños y jitter de 2-5 s (implementado) es consistente con ese propósito.
- La lectura completa de los términos de uso de cada cadena queda como item abierto de F0; si alguno prohibiera el acceso automatizado, esa fuente se excluye y se documenta.

## Referencias nutricionales (item abierto de F0)

- Fuente obligatoria del plan: Tablas Peruanas de Composición de Alimentos (CENAN/INS). Verificado en el repositorio institucional del INS (`repositorio.ins.gob.pe`): ediciones 1996 (624 alimentos), 2009 (8va, 674 alimentos, 20 nutrientes) y 2017 (10ma edición, 142 p.), más una versión actualizada en el mismo repositorio con proceso de actualización bienal. Descarga pública y gratuita desde el repositorio oficial.
- Derechos: publicación institucional con copyright del Ministerio de Salud / INS (2009: "©Ministerio de Salud, 2009"). No se encontró licencia abierta explícita (tipo Creative Commons) en las páginas del repositorio; el uso estándar es con citación de la fuente, como el propio repositorio especifica en su formato de citación.
- Item abierto que permanece: confirmación formal de los términos de uso y redistribución con el INS (vía consulta directa) si el producto redistribuyera los datos más allá de citarlos. Para el uso interno del solver (consultar valores, citar fuente por fila) la vía del repositorio oficial es suficiente.
- Plan de adquisición: descargar la 10ma edición (2017) y la versión actualizada bienal, extraer la composición por 100 g de los 43 alimentos canónicos para los 8 nutrientes MVP, con citación por fila en `dbo.nutriente_alimento`.
- Respaldo: requerimientos de Minsa/INS, con FAO/WHO/EFSA como alternativa documentada.
