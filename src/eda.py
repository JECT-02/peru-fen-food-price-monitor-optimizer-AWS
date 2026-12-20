from datetime import date

import pandas as pd

from src.db import conectar

CONSULTA_MAYORISTA = (
    "SELECT producto_sisap, variedad, fecha_dato, precio_min, precio_prom, precio_max "
    "FROM dbo.precio_mayorista WHERE mercado = '15011501'"
)
CONSULTA_RETAIL = (
    "SELECT p.nombre_canonico AS producto, n.cadena, n.fecha_hora_consulta, "
    "n.tipo_presentacion, n.precio_por_kg, n.precio_por_l, n.numero_unidades, "
    "n.precio_por_unidad, n.producto_encontrado "
    "FROM dbo.producto_precio_neto n "
    "JOIN dbo.producto p ON p.producto_id = n.producto_id"
)


def puntaje_z(valor: float, serie: pd.Series) -> float | None:
    desviacion = serie.std()
    if not desviacion or desviacion != desviacion:
        return None
    return (valor - serie.mean()) / desviacion


def z_modificado(valor: float, serie: pd.Series) -> float | None:
    mediana = serie.median()
    mad = (serie - mediana).abs().median()
    if mad == 0 or mad != mad:
        return None
    return 0.6745 * (valor - mediana) / mad


def cercas_iqr(serie: pd.Series, k: float = 1.5) -> tuple:
    q1 = serie.quantile(0.25)
    q3 = serie.quantile(0.75)
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def serie_basal(df: pd.DataFrame, producto: str, variedad: str | None) -> pd.Series:
    seleccion = df["producto_sisap"] == producto
    if variedad is not None:
        seleccion &= df["variedad"] == variedad
    serie = df[seleccion].sort_values("fecha_dato")
    return serie.set_index("fecha_dato")["precio_prom"]


def variaciones_diarias(serie: pd.Series) -> pd.Series:
    return serie.pct_change().dropna()


def asimetria(serie: pd.Series) -> float:
    desviacion = serie.std()
    if not desviacion or desviacion != desviacion:
        return 0.0
    return 3 * (serie.mean() - serie.median()) / desviacion


def cargar_mayorista(cn) -> pd.DataFrame:
    df = pd.read_sql(CONSULTA_MAYORISTA, cn)
    df["fecha_dato"] = pd.to_datetime(df["fecha_dato"])
    return df


def cargar_retail(cn) -> pd.DataFrame:
    df = pd.read_sql(CONSULTA_RETAIL, cn)
    df["precio_base"] = df["precio_por_kg"].fillna(df["precio_por_l"])
    df = df[df["precio_base"].notna()]
    return df.sort_values("fecha_hora_consulta").drop_duplicates(
        ["producto", "cadena"], keep="last"
    )


def integridad(df: pd.DataFrame) -> dict:
    reporte = {
        "registros": len(df),
        "dias": df["fecha_dato"].dt.date.nunique(),
        "nulos_prom": int(df["precio_prom"].isna().sum()),
        "negativos": int((df[["precio_min", "precio_prom", "precio_max"]] < 0)
                         .any(axis=1).sum()),
        "min_mayor_que_max": int((df["precio_min"] > df["precio_max"]).sum()),
        "prom_fuera_de_rango": int(((df["precio_prom"] < df["precio_min"])
                                    | (df["precio_prom"] > df["precio_max"])).sum()),
    }
    duplicados = df.groupby(["producto_sisap", "variedad", "fecha_dato"]).size()
    reporte["duplicados"] = int((duplicados > 1).sum())
    return reporte


def estadisticas_series(df: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for (producto, variedad), grupo in df.groupby(["producto_sisap", "variedad"]):
        serie = grupo.sort_values("fecha_dato").set_index("fecha_dato")["precio_prom"]
        fence_baja, fence_alta = cercas_iqr(serie)
        variaciones = variaciones_diarias(serie)
        filas.append({
            "serie": variedad or producto,
            "producto": producto,
            "n": len(serie),
            "media": serie.mean(),
            "mediana": serie.median(),
            "desviacion": serie.std(),
            "cv_pct": 100 * serie.std() / serie.mean() if serie.mean() else None,
            "asimetria": asimetria(serie),
            "p95": serie.quantile(0.95),
            "min": serie.min(),
            "max": serie.max(),
            "outliers_z3": int((serie.map(lambda v: (puntaje_z(v, serie) or 0))
                                .abs() > 3).sum()),
            "outliers_modz": int((serie.map(lambda v: (z_modificado(v, serie) or 0))
                                  .abs() > 3.5).sum()),
            "outliers_iqr15": int(((serie < fence_baja) | (serie > fence_alta)).sum()),
            "salto_max_pct": 100 * variaciones.abs().max() if len(variaciones) else 0,
            "dias_salto_gt30": int((variaciones.abs() > 0.30).sum()),
        })
    tabla = pd.DataFrame(filas)
    return tabla.sort_values("cv_pct", ascending=False)


def distribucion_global_variaciones(df: pd.DataFrame) -> dict:
    todas = pd.concat([
        variaciones_diarias(serie_basal(df, producto, variedad))
        for (producto, variedad) in df.groupby(
            ["producto_sisap", "variedad"]
        ).size().index
    ])
    todas = todas.dropna()
    return {
        "n": len(todas),
        "p50_pct": 100 * todas.abs().quantile(0.50),
        "p90_pct": 100 * todas.abs().quantile(0.90),
        "p99_pct": 100 * todas.abs().quantile(0.99),
        "max_pct": 100 * todas.abs().max(),
        "gt30": int((todas.abs() > 0.30).sum()),
        "gt100": int((todas.abs() > 1.00).sum()),
        "gt300": int((todas.abs() > 3.00).sum()),
    }


def tendencia_mensual(df: pd.DataFrame, producto: str, variedad: str | None) -> pd.Series:
    serie = serie_basal(df, producto, variedad)
    medias = serie.groupby(pd.Grouper(freq="MS")).median()
    return medias.dropna()


def dispersion_retail(df: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for producto, grupo in df.groupby("producto"):
        valores = grupo["precio_base"]
        filas.append({
            "producto": producto,
            "n_tiendas": len(grupo),
            "media": valores.mean(),
            "mediana": valores.median(),
            "cv_pct": 100 * valores.std() / valores.mean() if valores.mean() else None,
            "ratio_extremos": valores.max() / valores.min() if valores.min() else None,
        })
    return pd.DataFrame(filas).sort_values("cv_pct", ascending=False)


def main() -> None:
    cn = conectar()
    mayorista = cargar_mayorista(cn)
    retail = cargar_retail(cn)
    cn.close()

    print("=== 1. INTEGRIDAD DE LA SERIE MAYORISTA ===")
    for clave, valor in integridad(mayorista).items():
        print(f"  {clave}: {valor}")

    print("\n=== 2. ESTADISTICAS POR SERIE (ordenado por cv) ===")
    estadisticas = estadisticas_series(mayorista)
    columnas = ["serie", "n", "media", "mediana", "cv_pct", "asimetria",
                "outliers_z3", "outliers_modz", "outliers_iqr15",
                "salto_max_pct", "dias_salto_gt30"]
    print(estadisticas[columnas].to_string(index=False, float_format=lambda v: f"{v:.2f}"))

    print("\n=== 3. COMPARACION DE METODOS DE OUTLIERS (suma sobre 41 series) ===")
    print(f"  z-score >3s        : {estadisticas['outliers_z3'].sum()}")
    print(f"  z modificado >3.5  : {estadisticas['outliers_modz'].sum()}")
    print(f"  cerca IQR 1.5      : {estadisticas['outliers_iqr15'].sum()}")

    print("\n=== 4. VARIACIONES DIARIAS GLOBALES ===")
    for clave, valor in distribucion_global_variaciones(mayorista).items():
        print(f"  {clave}: {valor}")

    print("\n=== 5. TENDENCIA MENSUAL (mediana, series mas volatiles) ===")
    for _, fila in estadisticas.head(4).iterrows():
        serie = tendencia_mensual(mayorista, fila["producto"], None) \
            if fila["producto"] == fila["serie"] else \
            tendencia_mensual(mayorista, fila["producto"], fila["serie"])
        print(f"  {fila['serie']}:")
        for mes, valor in serie.items():
            print(f"    {mes.strftime('%Y-%m')}: S/ {valor:.2f}")

    print("\n=== 6. DISPERSION RETAIL (4 tiendas, dia actual) ===")
    dispersion = dispersion_retail(retail)
    print(dispersion.to_string(index=False, float_format=lambda v: f"{v:.2f}"))


if __name__ == "__main__":
    main()
