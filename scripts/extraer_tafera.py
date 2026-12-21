import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TEXTO = (RAIZ / "docs" / "tafera_2016_texto.txt").read_text(encoding="utf-8")
SALIDA = RAIZ / "docs" / "tafera_factores.json"

NUMERICO = set("0123456789,")
PATRON_COD = re.compile(r"^\d{1,2}-\d{1,3}$")


def es_numerico(token: str) -> bool:
    return bool(token) and all(c in NUMERICO for c in token)


def paginas() -> list:
    partes = re.split(r"=== PAGINA (\d+) ===", TEXTO)
    return [(int(partes[i]), partes[i + 1]) for i in range(1, len(partes), 2)]


def factores_coccion() -> dict:
    factores = {}
    for numero, contenido in paginas():
        if "FACTORES DE CONVERSIÓN" not in contenido:
            continue
        lineas = [l.strip() for l in contenido.splitlines() if l.strip()]
        lineas = [l for l in lineas if not l.startswith("FACTORES")
                  and "Tablas auxiliares" not in l
                  and "Instituto Nacional" not in l
                  and "de Salud" not in l and "Ministerio" not in l
                  and "Centro Nacional" not in l
                  and "GRUPO ALIMENTO" not in l and "CONVERSIÓNTIPO" not in l
                  and l not in ("CEREALES Y DERIVADOS", "UNIDAD DE CONSUMO")]
        grupos = []
        bloque = []
        for linea in lineas:
            if es_numerico(linea):
                bloque.append(linea)
            else:
                if bloque:
                    grupos.append(bloque)
                bloque = [linea]
        if bloque:
            grupos.append(bloque)
        if len(grupos) != 2:
            continue
        texto, valores = grupos
        mitad = len(texto) // 2
        nombres = texto[:mitad]
        preparaciones = texto[mitad:]
        if not (len(nombres) == len(preparaciones) == len(valores)):
            continue
        for nombre, preparacion, valor in zip(nombres, preparaciones, valores):
            clave = (nombre.strip().rstrip("*").strip().lower(),
                     preparacion.strip().lower())
            factores[clave] = float(valor.replace(",", "."))
    return factores


def parte_comestible() -> dict:
    resultados = {}
    for numero, contenido in paginas():
        if "1. Cereales y derivados" not in contenido and \
           "2. " not in contenido[:200] and "COD." not in contenido:
            continue
        lineas = [l.strip() for l in contenido.splitlines() if l.strip()]
        codigos = [l for l in lineas if PATRON_COD.match(l)]
        if not codigos:
            continue
        filas = len(codigos)
        numericos = [l for l in lineas if es_numerico(l)]
        esperado = filas * 13
        if len(numericos) != esperado:
            continue
        valores = [float(v.replace(",", ".")) for v in numericos]
        unidades = [l for l in lineas if not es_numerico(l)
                    and not PATRON_COD.match(l)
                    and "COD." not in l and "PESO" not in l and "g" != l]
        nombre = " ".join(
            l for l in lineas if not es_numerico(l) and not PATRON_COD.match(l)
            and len(l.split()) <= 4 and not any(
                cabecera in l for cabecera in (
                    "COMESTIBLE", "Prote", "Grasa", "Carbohidratos", "Fibra",
                    "Calcio", "Zinc", "Hierro", "Vitamina", "VALOR", "Energía",
                    "PESO", "Bruto", "Neto", "Tablas", "Instituto",
                    "Centro", "Ministerio", "de Salud", "UNIDAD"))
        ).strip()
        for indice in range(filas):
            base = indice * 2
            bruto = valores[base]
            neto = valores[base + 1]
            bloque = valores[2 * filas:]
            resultados.setdefault(nombre.strip().lower(), []).append({
                "codigo": codigos[indice],
                "unidad": unidades[indice] if indice < len(unidades) else "",
                "peso_bruto_g": bruto,
                "peso_neto_g": neto,
                "energia": bloque[indice],
                "proteina": bloque[filas + indice],
                "grasa": bloque[2 * filas + indice],
                "carbohidrato": bloque[3 * filas + indice],
                "fibra": bloque[4 * filas + indice],
                "calcio": bloque[5 * filas + indice],
                "zinc": bloque[6 * filas + indice],
                "hierro": bloque[7 * filas + indice],
                "vitamina_a": bloque[8 * filas + indice],
                "vitamina_c": bloque[9 * filas + indice],
                "porcentaje_parte_comestible": bloque[10 * filas + indice],
            })
    return resultados


def main() -> None:
    factores = factores_coccion()
    parte = parte_comestible()
    print(f"factores de coccion: {len(factores)} | alimentos en medidas caseras: {len(parte)}")
    SALIDA.write_text(json.dumps({
        "factores_coccion": {f"{a}|{b}": v for (a, b), v in factores.items()},
        "medidas_caseras": parte,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    for clave in ("arroz blanco corriente", "papa amarilla", "zanahoria"):
        coincidencias = {k: v for k, v in factores.items() if clave in k[0]}
        print(f"FC {clave}: {coincidencias}")
    for clave in ("papa", "zanahoria", "plátano"):
        coincidencias = {k: v for k, v in parte.items() if clave in k}
        if coincidencias:
            primero = list(coincidencias.values())[0][0]
            print(f"PARTE {clave}: {primero['peso_bruto_g']} g bruto -> "
                  f"{primero['peso_neto_g']} g neto | "
                  f"{primero['porcentaje_parte_comestible']}% comestible")


if __name__ == "__main__":
    main()
