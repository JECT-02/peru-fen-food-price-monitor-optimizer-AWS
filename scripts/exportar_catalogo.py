import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.db import conectar

NUTRIENTES = ("kcal", "proteina", "grasa", "carbohidrato",
              "hierro", "calcio", "vitamina_a", "vitamina_c")


def main() -> None:
    cn = conectar()
    cursor = cn.cursor()
    cursor.execute(
        "SELECT p.producto_id, p.nombre_canonico, p.grupo, n.nutriente, "
        "n.valor_por_100g FROM dbo.producto p "
        "JOIN dbo.nutriente_alimento n ON n.producto_id = p.producto_id"
    )
    alimentos = {}
    for pid, nombre, grupo, nutriente, valor in cursor.fetchall():
        entrada = alimentos.setdefault(pid, {
            "id": pid, "nombre": nombre, "grupo": grupo, "nutrientes": {},
        })
        entrada["nutrientes"][nutriente] = (
            float(valor) if valor is not None else None
        )
    cursor.execute(
        "SELECT p.producto_id, f.desperdicio, f.rendimiento_coccion "
        "FROM dbo.producto p "
        "LEFT JOIN dbo.factor_conversion f ON f.producto_id = p.producto_id"
    )
    for pid, desperdicio, rendimiento in cursor.fetchall():
        if pid in alimentos:
            alimentos[pid]["desperdicio"] = (
                float(desperdicio) if desperdicio is not None else 0.0
            )
            alimentos[pid]["rendimiento_coccion"] = (
                float(rendimiento) if rendimiento is not None else None
            )
    cursor.execute(
        "SELECT p.producto_id, l.porcion_minima_g, l.porcion_maxima_g, l.estado "
        "FROM dbo.producto p "
        "LEFT JOIN dbo.limite_porcion l ON l.producto_id = p.producto_id"
    )
    for pid, minima, maxima, estado in cursor.fetchall():
        if pid in alimentos:
            alimentos[pid]["porcion_minima_g"] = (
                float(minima) if minima is not None else None
            )
            alimentos[pid]["porcion_maxima_g"] = (
                float(maxima) if maxima is not None else None
            )
            alimentos[pid]["estado_limites"] = estado
    cursor.execute(
        "SELECT grupo_etario, nutriente, cantidad_diaria, unidad, fuente "
        "FROM dbo.requerimiento_diario"
    )
    requerimientos = []
    for grupo, nutriente, cantidad, unidad, fuente in cursor.fetchall():
        requerimientos.append({
            "grupo_etario": grupo, "nutriente": nutriente,
            "cantidad_diaria": float(cantidad), "unidad": unidad,
            "fuente": fuente,
        })
    cursor.execute(
        "SELECT sexo, edad_etiqueta, edad_meses_min, edad_meses_max, area, "
        "nivel_actividad, kcal, fuente "
        "FROM dbo.requerimiento_energia_edad "
        "ORDER BY sexo, edad_meses_min, area, nivel_actividad"
    )
    energia_por_edad = []
    for (sexo, etiqueta, minimo, maximo, area, nivel, kcal,
         fuente) in cursor.fetchall():
        energia_por_edad.append({
            "sexo": sexo, "edad_etiqueta": etiqueta,
            "edad_meses_min": int(minimo),
            "edad_meses_max": int(maximo) if maximo is not None else None,
            "area": area, "nivel_actividad": nivel,
            "kcal": int(kcal), "fuente": fuente,
        })
    salida = {
        "fuente_nutricional": "Tablas Peruanas de Composicion de Alimentos, "
                              "CENAN-INS, 10ma ed. 2017",
        "fuente_requerimientos": "Informe Tecnico CENAN-INS 2013/2015 y "
                                 "FAO/WHO/UNU 2007; grasa y carbohidrato "
                                 "propuestos (pendiente validacion)",
        "fuente_energia_por_edad": "Anexo 2, Requerimientos de energia para "
                                   "la poblacion peruana, CENAN-INS "
                                   "2012/2015",
        "alimentos": sorted(alimentos.values(), key=lambda a: a["id"]),
        "requerimientos": requerimientos,
        "energia_por_edad": energia_por_edad,
    }
    destino = RAIZ / "data" / "catalogo_nutricional.json"
    destino.write_text(
        json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"catalogo exportado: {len(alimentos)} alimentos, "
          f"{len(requerimientos)} requerimientos, "
          f"{len(energia_por_edad)} filas de energia por edad")


if __name__ == "__main__":
    main()
