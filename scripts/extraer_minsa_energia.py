import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import pymupdf

RAIZ = Path(__file__).resolve().parents[1]
PDF = RAIZ / "docs" / "fuente_minsa_requerimientos.pdf"
SALIDA = RAIZ / "docs" / "minsa_energia_edad.json"

PAGINAS = {"varon": 51, "mujer": 52}
FUENTE = ("Anexo 2, Requerimientos de energia para la poblacion peruana "
          "segun grupos de edad, sexo y area geografica, "
          "CENAN-INS 2012/2015")
EDADES_FUERA_DE_ALCANCE = ("Trimestre", "meses de", "Primeros")


def numero(texto: str):
    valor = (texto or "").strip().replace(",", ".")
    try:
        return float(valor)
    except ValueError:
        return None


def rango_edad(etiqueta: str) -> tuple:
    texto = etiqueta.strip().lower()
    mes = re.fullmatch(r"(\d+)\s*m", texto)
    if mes:
        mes_n = int(mes.group(1))
        return mes_n, mes_n
    rango = re.fullmatch(r"(\d+)\s*a\s*(\d+).*", texto)
    if rango:
        return int(rango.group(1)) * 12, (int(rango.group(2)) + 1) * 12 - 1
    if texto.startswith("60"):
        return 720, None
    anio = re.fullmatch(r"(\d+)\s*a.*", texto)
    if anio:
        inicio = int(anio.group(1))
        return inicio * 12, inicio * 12 + 11
    raise ValueError(f"etiqueta de edad no reconocida: {etiqueta}")


def filas_edad(tabla: list, sexo: str) -> list:
    filas = []
    for fila in tabla:
        etiqueta = (fila[1] or "").strip()
        if not etiqueta or any(k in etiqueta for k in
                               EDADES_FUERA_DE_ALCANCE):
            continue
        valores = [numero(v) for v in fila]
        valores = [v for v in valores if v is not None]
        if len(valores) < 5:
            continue
        peso_urbano, peso_rural = valores[0], valores[1]
        kcal = valores[2:]
        minimo, maximo = rango_edad(etiqueta)
        base = {
            "sexo": sexo,
            "edad_etiqueta": etiqueta,
            "edad_meses_min": minimo,
            "edad_meses_max": maximo,
            "mediana_peso_urbana_kg": peso_urbano,
            "mediana_peso_rural_kg": peso_rural,
            "fuente": FUENTE,
        }
        if len(kcal) == 3:
            filas.append({**base, "area": "urbana", "nivel_actividad": None,
                          "kcal": int(kcal[0])})
            filas.append({**base, "area": "rural", "nivel_actividad": None,
                          "kcal": int(kcal[1])})
            filas.append({**base, "area": "nacional", "nivel_actividad": None,
                          "kcal": int(kcal[2])})
        elif len(kcal) == 7:
            for area, i in (("urbana", 0), ("rural", 3)):
                filas.append({**base, "area": area,
                              "nivel_actividad": "ligera",
                              "kcal": int(kcal[i])})
                filas.append({**base, "area": area,
                              "nivel_actividad": "no_ligera",
                              "kcal": int(kcal[i + 1])})
                filas.append({**base, "area": area,
                              "nivel_actividad": "promedio",
                              "kcal": int(kcal[i + 2])})
            filas.append({**base, "area": "nacional",
                          "nivel_actividad": None, "kcal": int(kcal[6])})
        else:
            raise ValueError(
                f"cantidad de valores kcal inesperada ({len(kcal)}) en "
                f"{sexo} {etiqueta}: {kcal}")
    return filas


def extraer() -> list:
    doc = pymupdf.open(PDF)
    filas = []
    for sexo, pagina in PAGINAS.items():
        tabla = doc[pagina].find_tables().tables[0].extract()
        filas.extend(filas_edad(tabla, sexo))
    return filas


def main() -> None:
    filas = extraer()
    SALIDA.write_text(json.dumps(filas, ensure_ascii=False, indent=1),
                      encoding="utf-8")
    por_edad = {}
    for f in filas:
        clave = (f["edad_meses_min"], f["edad_etiqueta"], f["sexo"])
        por_edad.setdefault(clave, 0)
        por_edad[clave] += 1
    print(f"filas: {len(filas)} | grupos edad-sexo: {len(por_edad)}")
    for (minimo, etiqueta, sexo), n in sorted(por_edad.items()):
        muestra = [f for f in filas if f["edad_etiqueta"] == etiqueta][0]
        print(f"  {sexo:5s} {etiqueta:15s} desde {minimo:3d} m "
              f"filas={n} kcal={muestra['kcal']}")


if __name__ == "__main__":
    main()
