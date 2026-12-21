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

- Fuente obligatoria del plan: Tablas Peruanas de Composición de Alimentos (CENAN/INS). Las tablas se publican en el portal del INS (`ins.gob.pe`) como documento de acceso público; la verificación formal de la licencia de uso y redistribución (si permite el uso en un producto que consulta precios y compone canastas) queda pendiente. Sin esa verificación, F1 no arranca (gate del roadmap).
- Respaldo: requerimientos de Minsa/INS, con FAO/WHO/EFSA como alternativa documentada.
