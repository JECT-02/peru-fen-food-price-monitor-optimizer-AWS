import time
from urllib.parse import quote

import httpx


def construir_url(base: str, termino: str, resultados: int) -> str:
    return (
        f"{base}/api/catalog_system/pub/products/search"
        f"?ft={quote(termino)}&_from=0&_to={max(0, resultados - 1)}"
    )


def descargar(cliente: httpx.Client, url: str, cabeceras: dict,
              reintentos: int, timeout: float) -> tuple:
    respuesta = None
    error = None
    for intento in range(1, reintentos + 1):
        try:
            respuesta = cliente.get(url, headers=cabeceras, timeout=timeout)
            if respuesta.status_code in (200, 206):
                return respuesta, None, intento
            error = f"codigo_http={respuesta.status_code}"
        except httpx.HTTPError as excepcion:
            error = str(excepcion)
        time.sleep(2 ** intento)
    return respuesta, error, reintentos
