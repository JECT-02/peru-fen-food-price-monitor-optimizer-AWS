import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db import conectar

DDL = """
IF OBJECT_ID('dbo.requerimiento_energia_edad') IS NULL
CREATE TABLE dbo.requerimiento_energia_edad (
    id INT IDENTITY PRIMARY KEY,
    sexo varchar(10) NOT NULL,
    edad_etiqueta varchar(20) NOT NULL,
    edad_meses_min int NOT NULL,
    edad_meses_max int NULL,
    area varchar(12) NOT NULL,
    nivel_actividad varchar(12) NULL,
    mediana_peso_urbana_kg decimal(5,2) NULL,
    mediana_peso_rural_kg decimal(5,2) NULL,
    kcal int NOT NULL,
    fuente varchar(600) NOT NULL
)
"""


def main() -> None:
    filas = json.loads((Path(__file__).resolve().parents[1] / "docs" /
                        "minsa_energia_edad.json").read_text(
                            encoding="utf-8"))
    cn = conectar()
    cur = cn.cursor()
    cur.execute(DDL)
    cur.execute("DELETE FROM dbo.requerimiento_energia_edad")
    for f in filas:
        cur.execute(
            "INSERT INTO dbo.requerimiento_energia_edad (sexo, "
            "edad_etiqueta, edad_meses_min, edad_meses_max, area, "
            "nivel_actividad, mediana_peso_urbana_kg, "
            "mediana_peso_rural_kg, kcal, fuente) VALUES (?, ?, ?, ?, ?, "
            "?, ?, ?, ?, ?)",
            f["sexo"], f["edad_etiqueta"], f["edad_meses_min"],
            f["edad_meses_max"], f["area"], f["nivel_actividad"],
            f["mediana_peso_urbana_kg"], f["mediana_peso_rural_kg"],
            f["kcal"], f["fuente"])
    cn.commit()
    cur.execute("SELECT COUNT(*) FROM dbo.requerimiento_energia_edad")
    print("filas cargadas:", cur.fetchone()[0])


if __name__ == "__main__":
    main()
