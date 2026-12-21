import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

datos = json.load(open("docs/cenan_composicion.json", encoding="utf-8"))
patrones = ["fideo", "tallarín", "tallarin", "spaghetti", "macarr", "harina",
            "trigo", "betarraga", "remolacha", "limón", "café", "frejol",
            "pan francés", "quinua"]

for patron in patrones:
    p = patron.lower()
    coincidencias = [
        (k, v["nombre"], v.get("kcal"))
        for k, v in datos.items()
        if p in v.get("nombre", "").lower()
    ]
    print(f"[{patron}]: {len(coincidencias)}")
    for c in coincidencias[:8]:
        print("   ", c)
