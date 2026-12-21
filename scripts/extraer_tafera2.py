import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

MARCA_VALOR = {"-", ".", "*"}
NUMERICO = set("0123456789,")


def es_valor(token: str) -> bool:
    token = token.strip()
    if token in MARCA_VALOR:
        return True
    return bool(token) and all(c in NUMERICO for c in token) and token.count(".") == 0


def numero_seguro(token: str) -> float | None:
    token = token.strip()
    if token in MARCA_VALOR or not re.fullmatch(r"\d+(?:,\d+)?", token):
        return None
    return float(token.replace(",", "."))


def filtrar(lineas: list) -> list:
    ruido = ("Instituto", "Centro", "Ministerio", "PERÚ", "Tablas auxiliares",
             "GRUPO", "ALIMENTO", "FACTOR DE", "CONVERSIÓN", "TIPO DE COCCIÓN",
             "CEREALES", "VERDURAS", "FRUTAS", "PESCADO", "CRUSTÁCEOS",
             "CARNES", "POLLO", "RES", "PAT", "LLAMA", "HUEVO", "LEGUMINOSAS",
             "TUBÉRCULOS", "CERDO", "CONEJO", "CUY", "PAVO", "## ", "- **",
             "### ", "FACTORES DE CONVERSIÓN", "- Words", "- ", "VERSIÓN", "COMESTIBLE", "Prote", "Grasa",
             "Carbohidratos", "Fibra", "Calcio", "Zinc", "Hierro", "Vitamina",
             "VALOR", "Energía", "PESO", "Bruto", "Neto", "UNIDAD", "COD.",
             "ALIMENTO", "CÓDIGO", "NOMBRE", "Composición", "de Salud",
             "de Saludy")
    resultado = []
    for linea in lineas:
        limpio = linea.strip()
        if not limpio or limpio in ("Y DERIV", "ADOS", "ALIZAS", "Y MARISCOS",
                                    "Y DER", "DER", "ADOS", "mg", "g", "gg",
                                    "ug", "kcal", "GRUPO"):
            continue
        if any(limpio.startswith(r) for r in ruido):
            continue
        if re.fullmatch(r"\d{1,3}", limpio):
            continue
        if limpio.startswith(("* :", "ω", "φ", "Para este factor",
                              "Para éste")):
            continue
        resultado.append(limpio)
    return resultado


def segmentar(lineas: list) -> list:
    segmentos = []
    indice = 0
    while indice < len(lineas):
        inicio = indice
        while indice < len(lineas) and not es_valor(lineas[indice]):
            indice += 1
        texto = lineas[inicio:indice]
        valores = []
        while indice < len(lineas) and es_valor(lineas[indice]):
            valores.append(lineas[indice])
            indice += 1
        if texto or valores:
            segmentos.append((texto, valores))
    return segmentos


def extraer_fc() -> dict:
    lineas = filtrar((RAIZ / "docs" / "tafera_fc_parseado.md")
                     .read_text(encoding="utf-8").splitlines())
    factores = {}
    indice = 0
    while indice < len(lineas):
        bloque_texto = []
        while indice < len(lineas) and not es_valor(lineas[indice]):
            bloque_texto.append(lineas[indice])
            indice += 1
        bloque_valores = []
        while indice < len(lineas) and es_valor(lineas[indice]):
            bloque_valores.append(lineas[indice])
            indice += 1
        if not bloque_valores or len(bloque_texto) != 2 * len(bloque_valores):
            continue
        mitad = len(bloque_texto) // 2
        nombres = bloque_texto[:mitad]
        preparaciones = bloque_texto[mitad:]
        for nombre, preparacion, valor in zip(nombres, preparaciones, bloque_valores):
            clave = nombre.lower().rstrip("*").strip()
            if not clave:
                continue
            factor = None
            if valor not in MARCA_VALOR:
                factor = numero_seguro(valor)
            factores.setdefault(clave, {})[preparacion.lower()] = factor
    return factores


def extraer_medidas() -> dict:
    lineas = filtrar((RAIZ / "docs" / "tafera_medidas_parseado.md")
                     .read_text(encoding="utf-8").splitlines())
    PATRON_COD = re.compile(r"^\d{1,2}-\d{1,3}$")
    resultados = {}
    indice = 0
    while indice < len(lineas):
        codigos = []
        while indice < len(lineas) and PATRON_COD.match(lineas[indice]):
            codigos.append(lineas[indice])
            indice += 1
        if not codigos:
            indice += 1
            continue
        filas = len(codigos)
        otros = []
        valores = []
        while indice < len(lineas):
            if PATRON_COD.match(lineas[indice]):
                break
            if es_valor(lineas[indice]):
                valores.append(lineas[indice])
            else:
                otros.append(lineas[indice])
            indice += 1
        if len(valores) < 13 * filas or (len(valores) - 2 * filas) % filas:
            continue
        base = valores[:2 * filas]
        resto = valores[2 * filas:]
        columnas_utiles = 11
        bloques = {i: resto[i * filas:(i + 1) * filas]
                   for i in range(columnas_utiles)}
        nombre = " ".join(otros[-3:]).strip()
        filas_salida = resultados.setdefault(nombre, [])
        for indice_fila in range(filas):
            porcentaje = bloques[10][indice_fila]
            filas_salida.append({
                "codigo": codigos[indice_fila],
                "unidad": otros[indice_fila] if indice_fila < len(otros) - 3 else "",
                "peso_bruto_g": numero_seguro(base[2 * indice_fila]),
                "peso_neto_g": numero_seguro(base[2 * indice_fila + 1]),
                "porcentaje_parte_comestible": numero_seguro(porcentaje),
            })
    return resultados


def main() -> None:
    factores = extraer_fc()
    medidas = extraer_medidas()
    print(f"factores FC: {sum(len(v) for v in factores.values())} sobre "
          f"{len(factores)} alimentos | medidas: {len(medidas)} alimentos")
    SALIDA = RAIZ / "docs" / "tafera_extraido.json"
    SALIDA.write_text(json.dumps({
        "factores": factores, "medidas": medidas,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    for clave in ("arroz blanco corriente", "papa amarilla, entera",
                  "frejol canario"):
        print(clave, "->", factores.get(clave))
    for clave in ("papa", "plátano de seda", "zanahoria"):
        coincidencias = {k: v for k, v in medidas.items() if clave in k}
        for k, v in list(coincidencias.items())[:1]:
            print(f"medidas {k}: {v[0]}")


if __name__ == "__main__":
    main()
