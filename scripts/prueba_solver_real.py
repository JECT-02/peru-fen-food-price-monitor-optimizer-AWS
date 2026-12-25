import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(RAIZ))

from src.api_planes import derivar_pisos_y_techos
from src.db import conectar
from src.requerimientos import requerimientos_persona
from src.solver import (
    NUTRIENTES,
    OBJETIVOS_MAX,
    OBJETIVOS_MIN,
    resolver,
)

GRUPOS_PROTEINA = ("Carnes y pescados", "Lacteos y huevos", "Legumbres")
GRUPOS_VERDURA = ("Hortalizas",)
PERSONA = {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
           "estatura_cm": 170.0, "actividad": "moderado"}
DIAS = 7


def precios_vigentes(cn) -> dict:
    cursor = cn.cursor()
    cursor.execute(
        "WITH recientes AS ("
        "  SELECT producto_id, cadena, MAX(fecha_hora_consulta) AS ultima "
        "  FROM dbo.producto_precio_neto GROUP BY producto_id, cadena"
        ") "
        "SELECT n.producto_id, MIN(COALESCE(n.precio_por_kg, n.precio_por_l)) "
        "FROM dbo.producto_precio_neto n "
        "JOIN recientes r ON r.producto_id = n.producto_id "
        "  AND r.cadena = n.cadena AND r.ultima = n.fecha_hora_consulta "
        "WHERE n.precio_por_kg IS NOT NULL OR n.precio_por_l IS NOT NULL "
        "GROUP BY n.producto_id"
    )
    return {pid: float(p) for pid, p in cursor.fetchall()}


def cargar_alimentos(cn) -> tuple:
    catalogo = json.loads(
        (RAIZ / "data" / "catalogo_nutricional.json").read_text(
            encoding="utf-8"))
    precios = precios_vigentes(cn)
    alimentos = []
    excluidos = []
    for entrada in catalogo["alimentos"]:
        precio = precios.get(entrada["id"])
        if precio is None or precio <= 0:
            excluidos.append((entrada["nombre"], "sin precio vigente"))
            continue
        if any(entrada["nutrientes"].get(n) is None for n in NUTRIENTES):
            excluidos.append((entrada["nombre"], "composicion incompleta"))
            continue
        alimentos.append({
            "id": entrada["id"],
            "nombre": entrada["nombre"],
            "grupo": entrada["grupo"],
            "precio_por_gramo": round(precio / 1000.0, 5),
            "desperdicio": float(entrada.get("desperdicio") or 0.0),
            "m_gramos": float(entrada.get("porcion_minima_g") or 50.0),
            "M_gramos": float(entrada.get("porcion_maxima_g") or 3500.0),
            "nutrientes": entrada["nutrientes"],
        })
    return alimentos, excluidos


def ejecutar(alimentos, requerimientos, objetivo, metas=None,
             presupuesto=None, pisos=None, techos=None) -> dict:
    inicio = time.perf_counter()
    solucion = resolver(
        alimentos, requerimientos, "balanceado",
        margen_abarrote=10.0,
        grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
        objetivo=objetivo, metas=metas,
        pisos_minimos=pisos, techos=techos,
        presupuesto=presupuesto,
    )
    return {"solucion": solucion,
            "segundos": round(time.perf_counter() - inicio, 3)}


def reportar(etiqueta: str, resultado: dict, requerimientos: dict) -> None:
    solucion = resultado["solucion"]
    estado = solucion["estado"]
    linea = (f"{etiqueta:16s} {estado:26s} {resultado['segundos']:5.3f} s")
    if str(estado).startswith("optimo"):
        linea += (f" | S/ {solucion['costo_alimentos']:7.2f} "
                  f"(total S/ {solucion['costo_total']:7.2f})")
        cobertura = min(
            round(100 * solucion["nutrientes"][n] / requerimientos[n], 1)
            for n in NUTRIENTES)
        linea += f" | cobertura minima {cobertura}%"
    print(linea)
    if estado == "infactible":
        return
    if etiqueta == "min_costo" and str(estado).startswith("optimo"):
        for alimento in solucion["alimentos"]:
            print(f"    {alimento['nombre']}: {alimento['gramos']} g | "
                  f"S/ {alimento['costo']}")


def main() -> None:
    cn = conectar()
    alimentos, excluidos = cargar_alimentos(cn)
    cn.close()
    config = json.loads((RAIZ / "data" / "seguridad_config.json").read_text(
        encoding="utf-8"))
    requerimientos = requerimientos_persona(PERSONA)
    semana = {n: round(v * DIAS, 2) for n, v in requerimientos.items()}
    pisos, techos = derivar_pisos_y_techos(requerimientos, config, DIAS)
    print(f"persona: {PERSONA}")
    print(f"requerimientos diarios: {requerimientos}")
    print(f"alimentos utilizables: {len(alimentos)} | excluidos: {excluidos}")

    base = ejecutar(alimentos, semana, "min_costo")
    reportar("min_costo", base, semana)
    solucion = base["solucion"]
    if not str(solucion["estado"]).startswith("optimo"):
        print("canasta base infactible: se detiene la verificacion")
        return
    costo_min = solucion["costo_alimentos"]
    presupuesto = round(costo_min * 1.5, 2)
    print(f"presupuesto para objetivos de maximizacion: S/ {presupuesto}")

    for objetivo, nutriente in OBJETIVOS_MAX.items():
        resultado = ejecutar(
            alimentos, semana, objetivo,
            metas={nutriente: (">=", semana[nutriente])},
            presupuesto=presupuesto, pisos=pisos, techos=techos)
        reportar(objetivo, resultado, semana)
    for objetivo, nutriente in OBJETIVOS_MIN.items():
        resultado = ejecutar(
            alimentos, semana, objetivo,
            metas={nutriente: ("<=", semana[nutriente])},
            presupuesto=presupuesto, pisos=pisos, techos=techos)
        reportar(objetivo, resultado, semana)


if __name__ == "__main__":
    main()
