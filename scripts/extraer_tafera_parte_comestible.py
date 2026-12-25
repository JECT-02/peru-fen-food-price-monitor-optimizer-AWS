import json
import re
import sys
import unicodedata
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import pymupdf

RAIZ = Path(__file__).resolve().parents[1]
PDF = RAIZ / "docs" / "tafera_medidas.pdf"
SALIDA = RAIZ / "docs" / "tafera_parte_comestible.json"

SIMBOLOS_NOTA = set("Ωπαιςμδφγξβλθκηστυχωçαβγδεζηθικλμνξοπρστυφχψω")


def normalizar(texto: str) -> str:
    limpio = unicodedata.normalize("NFKD", texto or "")
    limpio = "".join(c for c in limpio if not unicodedata.combining(c))
    limpio = re.sub(r"[^a-z0-9]+", " ", limpio.lower()).strip()
    return limpio


def limpiar_nombre(texto: str) -> str:
    nombre = (texto or "").strip()
    nombre = re.sub(r"[Ωπαιδςφγξβλθκηστυχω]+", " ", nombre)
    nombre = re.sub(r"[*†‡¶§]+", " ", nombre)
    nombre = re.sub(r"\s+", " ", nombre).strip(" ,;")
    return nombre


def numero(texto: str):
    valor = (texto or "").strip().replace(",", ".")
    try:
        return float(valor)
    except ValueError:
        return None


def extraer() -> list:
    doc = pymupdf.open(PDF)
    alimentos = []
    for pagina in doc:
        for tabla in pagina.find_tables().tables:
            filas = tabla.extract()
            if len(filas) < 4 or len(filas[0]) < 10:
                continue
            nombre_actual = None
            for fila in filas:
                codigo = (fila[0] or "").strip()
                if not re.fullmatch(r"(\d+-\d+\s*)+", codigo):
                    continue
                codigos = re.findall(r"\d+-\d+", codigo)
                porcentajes = [numero(v) for v in
                               re.split(r"\s+", (fila[-1] or "").strip())
                               if v.strip()]
                if len(porcentajes) == 1 and len(codigos) > 1:
                    porcentajes = porcentajes * len(codigos)
                crudo = limpiar_nombre(fila[1])
                if crudo:
                    nombre_actual = crudo
                if not nombre_actual:
                    continue
                for posicion, codigo_uno in enumerate(codigos):
                    alimentos.append({
                        "codigo": codigo_uno,
                        "nombre": nombre_actual,
                        "nombre_normalizado": normalizar(nombre_actual),
                        "unidad": limpiar_nombre(fila[2]),
                        "unidad_normalizada": normalizar(fila[2]),
                        "parte_comestible_pct": (
                            porcentajes[posicion]
                            if posicion < len(porcentajes) else None),
                    })
    return alimentos


def main() -> None:
    alimentos = extraer()
    únicos = {}
    for a in alimentos:
        previo = únicos.get(a["codigo"])
        if previo is None or (a["parte_comestible_pct"] is not None
                              and previo["parte_comestible_pct"] is None):
            únicos[a["codigo"]] = a
    final = sorted(únicos.values(), key=lambda a: a["codigo"])
    con_dato = [a for a in final if a["parte_comestible_pct"] is not None]
    sin_dato = [a["nombre"] for a in final if a["parte_comestible_pct"] is None]
    SALIDA.write_text(
        json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"alimentos: {len(final)} | con dato: {len(con_dato)} | "
          f"sin dato: {len(sin_dato)}")
    fuera_de_rango = [a for a in con_dato
                      if not 1 <= a["parte_comestible_pct"] <= 100]
    print(f"fuera de rango 1-100: {len(fuera_de_rango)}")
    for a in sin_dato[:20]:
        print("  sin dato:", a)


if __name__ == "__main__":
    main()
