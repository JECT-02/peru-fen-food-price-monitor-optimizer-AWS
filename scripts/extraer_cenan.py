import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TEXTO = RAIZ / "docs" / "cenan_2017_texto.txt"
SALIDA = RAIZ / "docs" / "cenan_composicion.json"

NUMERICO = set("0123456789,•*")


def es_numerico(token: str) -> bool:
    return bool(token) and all(c in NUMERICO for c in token)


def numero(token: str) -> float | None:
    limpio = token.strip("*")
    if not limpio or limpio == "•":
        return None
    return float(limpio.replace(",", "."))


def parsear() -> dict:
    entradas = {}
    for linea in TEXTO.read_text(encoding="utf-8").splitlines():
        tokens = linea.strip().split()
        if len(tokens) < 10:
            continue
        es_macro = (
            len(tokens) >= 11
            and tokens[0].isalpha() and len(tokens[0]) == 1
            and all(es_numerico(t) for t in tokens[-8:])
            and not es_numerico(tokens[2])
        )
        es_micro = (
            len(tokens) == 16
            and tokens[-2].isalpha() and len(tokens[-2]) == 1
            and es_numerico(tokens[-1]) and len(tokens[-1]) <= 3
            and all(es_numerico(t) for t in tokens[:-2])
        )
        if es_macro:
            nombre = " ".join(tokens[2:-8]).strip()
            if not nombre:
                continue
            kcal, kj, agua, proteina, grasa, carb_t, carb_d, fibra = (
                numero(v) for v in tokens[-8:]
            )
            clave = f"{tokens[0]} {tokens[1]}"
            entrada = entradas.setdefault(clave, {"codigo": clave, "nombre": nombre})
            entrada.update({
                "kcal": kcal, "proteina": proteina, "grasa": grasa,
                "carbohidrato": carb_t,
            })
            continue
        if es_micro:
            (ceniza, calcio, fosforo, zinc, hierro, caroteno, vitamina_a,
             tiamina, riboflavina, niacina, vitamina_c, folico, sodio,
             potasio) = (numero(v) for v in tokens[:-2])
            clave = f"{tokens[-2]} {tokens[-1]}"
            entrada = entradas.setdefault(clave, {"codigo": clave})
            entrada.update({
                "calcio": calcio, "hierro": hierro,
                "vitamina_a": vitamina_a, "vitamina_c": vitamina_c,
            })
    return entradas


def main() -> None:
    entradas = parsear()
    completos = sum(
        1 for e in entradas.values()
        if "nombre" in e and all(e.get(k) is not None for k in
                                 ("kcal", "proteina", "grasa", "carbohidrato",
                                  "calcio", "hierro", "vitamina_a",
                                  "vitamina_c"))
    )
    print(f"entradas parseadas: {len(entradas)} | con nombre y 8 nutrientes: {completos}")
    SALIDA.write_text(
        json.dumps(entradas, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    for clave in ("A 3", "D 4", "F 26"):
        print(clave, "->", entradas.get(clave))


if __name__ == "__main__":
    main()
