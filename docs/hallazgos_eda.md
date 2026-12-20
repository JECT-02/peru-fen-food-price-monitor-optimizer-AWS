# Hallazgos del EDA: serie mayorista de 6 meses y minorista de 4 tiendas

Analisis ejecutado con `src/eda.py` sobre la serie mayorista SISAP (Gran Mercado Mayorista de Lima, 20/06/2026 - 19/12/2026, 7,503 registros, 183 dias, 41 series producto x variedad) y el corte minorista de 4 tiendas (Plaza Vea, Wong, Metro, Vivanda). Branch `eda`. Nada de esto es suposicion: cada conclusion esta respaldada por un numero de la corrida.

## 1. Integridad: la limpieza no fue necesaria

7,503 registros evaluados: 0 nulos en precio promedio, 0 negativos, 0 casos de min > max, 0 promedios fuera del rango [min, max], 0 duplicados por (producto, variedad, fecha), 183 dias completos sin huecos.

Conclusion: la fuente oficial SISAP esta limpia a nivel estructural. En esta etapa, el descarte de valores por violacion de integridad no juega un rol; los problemas de datos que existen en el pipeline son de **identificacion** (matches falsos), no de valores corruptos.

## 2. Comparacion de metodos de outliers: el z-score clasico falla

Suma de outliers detectados sobre las 41 series (7,503 datos):

| Metodo | Detecciones |
|---|---|
| z-score clasico >3s | 35 |
| z modificado (MAD) >3.5 | 262 |
| cerca IQR (1.5) | 260 |

El z-score clasico detecta 7 veces menos que los metodos robustos. Motivo tecnico: **enmascaramiento**. En series con eventos de precio, los outliers inflan la desviacion estandar y se esconden a si mismos (serie Papa Color: z-score marca 0, z modificado marca 16). Ademas las series de precios mayoristas tienen asimetria positiva (medianas 1.05-1.30 en papas con asimetria 1.1-1.5): la media y la desviacion estandar no describen bien la cola.

**Decision: el detector de outliers del pipeline debe ser el z modificado (Iglewicz-Hoban, umbral 3.5) o la cerca IQR 1.5, no el z-score clasico.** El z-score >3s solo es aceptable si antes se verifica que la serie es simetrica y sin outliers, lo cual raramente ocurre en precios.

## 3. Media, mediana y cuando usar cada una

La media diverge de la mediana cuando la asimetria supera ~0.5 y hay eventos de precio:

| Serie | media | mediana | asimetria | veredicto |
|---|---|---|---|---|
| Papa Blanca | 1.35 | 1.05 | +1.37 | la media infla +29%; usar mediana |
| Haba Verde Serrana | 1.68 | 1.30 | +1.52 | usar mediana |
| Papa Color | 2.18 | 1.89 | +0.79 | usar mediana |
| Camote Morado | 2.24 | 2.23 | +0.03 | ambas equivalentes |
| Tomate | 3.32 | 3.33 | -0.04 | ambas equivalentes |

**Decision: mediana como medida central de todo el pipeline de monitoreo.** La media solo se acepta para reporte cuando |asimetria| < 0.5 y el z modificado no marca outliers en la ventana.

## 4. Outliers: no se descartan, son la senal

El hallazgo central del EDA. Los valores extremos de la serie son los aumentos drasticos que el proyecto existe para detectar, no errores:

| Serie | Jun 2026 (mediana) | Nov/Dic 2026 (mediana) | Variacion |
|---|---|---|---|
| Zanahoria | S/ 0.77 | S/ 3.02 (nov) | **+292%** |
| Papa Canchan | S/ 1.10 | S/ 5.43 (dic) | **+394%** |
| Papa Color | S/ 1.60 | S/ 5.18 (dic) | **+224%** |
| Papa Blanca | S/ 1.08 | S/ 2.70 (dic) | +150% |

Un pipeline que eliminara outliers con -3std destruiria exactamente la informacion valiosa. Corrobora ademas lo reportado por el INEI en noviembre (zanahoria +65% mensual).

**Regla de descarte adoptada (jerarquia):**
1. Descartar SIEMPRE por integridad: nulos, precios <= 0, min > max, prom fuera de [min, max], duplicados exactos. (En esta data: ninguno).
2. NO descartar outliers estadisticos de series de precios: son eventos de mercado. Se monitorean con medidas robustas (mediana, MAD, percentiles).
3. Outliers que son errores de identificacion (producto distinto bajo el mismo nombre) no se descartan: se corrige el match en entity resolution. Ejemplos detectados en retail: "Palitos de Harina" como harina (S/ 52.50/kg), "Harina 7 Semillas" (mezcla de postre) como harina, "Habas Fritas" como haba verde. El sintoma es consistente: outlier en la dispersion entre tiendas, no en la serie temporal.
4. +3s (o mejor, +3.5 MAD) sirve como bandera de revision, nunca como criterio de eliminacion.

## 5. Saltos diarios: la regla >300% no ve nada; el umbral real es ~30%

Distribucion de 7,462 variaciones dia a dia (todas las series):

| Percentil | |Variacion diaria| |
|---|---|
| p50 | 1.7% |
| p90 | 9.2% |
| p99 | 26.6% |
| maximo observado | 88.8% (Aji Rocoto, un dia) |

- Saltos >30%: 48 casos (0.64% de las variaciones) - anomalos pero reales.
- Saltos >100%: **0 en 6 meses**.
- Saltos >300%: **0 en 6 meses**.

**Decision: la regla del plan de ">300% para quarantine" se mantiene como chequeo de calidad extrema (error de unidad o carga), pero el umbral de ALERTA de salto debe fijarse en ~30% (p99 de la distribucion real).** Con 300% el sistema no habria alertado nunca en 6 meses de datos oficiales.

## 6. Series identicas: alias encontrados con evidencia estadistica

Papa Blanca y Papa Yungay tienen series **identicas** en los 183 dias (media 1.35, mediana 1.05, cv 49.10, salto max 44.54, outliers identicos). Conclusion: SISAP las cobra con el mismo precio y en retail ("Papa Blanca Yungay") son el mismo producto. Deben consolidarse a un solo `canonical_food_id` en entity resolution. Candidatos similares a revisar: Papa Canchan/Papa Color (correlacion de tendencia pero precios distintos: no consolidar).

## 7. Retail en 4 tiendas: la dispersion sigue siendo de presentaciones, no de precios

Con Vivanda incluida (n=4), los productos con dispersion alta se explican por matches mezclados o packs pequenos: fideos (cv 106%: fideos de arroz 250 g), harina (cv 97%: palitos de harina + mezcla de postre), aceite (cv 106%: premium vs galonera 5L). Los productos con match limpio siguen ajustados: pollo 5.8%, camote 5.6%, papa huayro 19.7% (sube por packs de Vivanda sin peso), leche evaporada 10.5%.

Observaciones operativas:
- La mediana entre tiendas como precio de referencia; el **minimo entre tiendas como precio accionable para el optimizador** (un hogar compra en la tienda mas barata).
- n_tiendas < 2 (ajo, pescado, aji en algunos cortes) debe marcarse en Gold como "sin comparacion posible".
- Vivanda trae packs sin peso en el nombre ("Papa Blanca Yungay" sin "x kg") que quedan incompletos: refuerza la necesidad del catalogo de factores de conversion.

## 8. Decisiones que este EDA fija para el pipeline final

1. Detector de outliers: z modificado >3.5 (MAD) para monitoreo; cerca IQR como respaldo; z-score clasico descartado por enmascaramiento.
2. Medida central: mediana en todas las agregaciones de Gold; media solo para series simetricas sin eventos.
3. No se eliminan outliers de series de precios; se eliminan/descartan solo violaciones de integridad y duplicados exactos.
4. Umbral de alerta de salto diario: 30%. La regla >300% queda como chequeo duro de calidad de datos.
5. Prioridad de entity resolution (lista con evidencia): consolidar Papa Blanca/Papa Yungay; separar "Habas Fritas", "Palitos de Harina", "Harina 7 Semillas", "Fideos de Arroz", tomate cherry y frutas en trozos de sus productos frescos base.
6. Catalogo de factores: obligatorio para unidades/atados/packs sin peso (huevos, lechuga, choclo, pan, apio, beterraga, packs de Vivanda).
