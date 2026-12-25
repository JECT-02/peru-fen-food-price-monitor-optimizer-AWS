import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db import conectar

FUENTE = ("Portal Alimentacion Saludable, CENAN-INS, Requerimientos "
          "Nutricionales por etapa de vida (vitaminas 2011, minerales 2014); "
          "hierro con biodisponibilidad moderada 10%; consultado 2026-12-25")
MICRONUTRIENTES = ("hierro", "calcio", "vitamina_a", "vitamina_c")
UNIDADES = {"hierro": "mg/dia", "calcio": "mg/dia",
            "vitamina_a": "mcg/dia", "vitamina_c": "mg/dia"}


def cargar_grupos() -> list:
    ruta = Path(__file__).resolve().parents[1] / "docs" / \
        "ins_micronutrientes_edad.json"
    return json.loads(ruta.read_text(encoding="utf-8"))["grupos"]


def main() -> None:
    datos = cargar_grupos()
    cn = conectar()
    cursor = cn.cursor()
    insertados = 0
    for grupo in datos:
        for nutriente in MICRONUTRIENTES:
            cursor.execute(
                "SELECT 1 FROM dbo.requerimiento_diario "
                "WHERE grupo_etario = ? AND nutriente = ?",
                grupo["grupo"], nutriente)
            existe = cursor.fetchone()
            if existe:
                cursor.execute(
                    "UPDATE dbo.requerimiento_diario SET cantidad_diaria = ?, "
                    "unidad = ?, fuente = ? "
                    "WHERE grupo_etario = ? AND nutriente = ?",
                    float(grupo[nutriente]), UNIDADES[nutriente], FUENTE,
                    grupo["grupo"], nutriente)
            else:
                cursor.execute(
                    "INSERT INTO dbo.requerimiento_diario (grupo_etario, "
                    "nutriente, cantidad_diaria, unidad, fuente) "
                    "VALUES (?, ?, ?, ?, ?)",
                    grupo["grupo"], nutriente, float(grupo[nutriente]),
                    UNIDADES[nutriente], FUENTE)
            insertados += 1
    cn.commit()
    cursor.execute("SELECT COUNT(*) FROM dbo.requerimiento_diario")
    total = cursor.fetchone()[0]
    print(f"filas escritas: {insertados} | total en requerimiento_diario: "
          f"{total}")


if __name__ == "__main__":
    main()
