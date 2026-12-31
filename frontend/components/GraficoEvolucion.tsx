"use client";

import { useId } from "react";

export type PuntoHistoria = {
  fecha: string;
  precio_min: number | null;
  precio_max: number | null;
  precio_mediana: number | null;
  unidad?: string | null;
  fuente: string;
};

export type DatosHistoria = {
  alimento: string;
  dias: number;
  puntos: PuntoHistoria[];
};

type Props = {
  alimento: string | null;
  dias: number;
  datos: DatosHistoria | null;
  cargando: boolean;
  error: string | null;
  onReintentar: () => void;
};

type PuntoValido = PuntoHistoria & {
  precio_min: number | null;
  precio_max: number | null;
};

function formatearSoles(valor: number, unidad?: string | null): string {
  const sufijo = unidad === "L" ? "L" : "kg";
  return `S/ ${valor.toFixed(2)}/${sufijo}`;
}

function fechaCorta(fecha: string, dias: number): string {
  const partes = fecha.slice(0, 10).split("-");
  if (partes.length !== 3) {
    return fecha;
  }
  const [, mes, dia] = partes;
  const [anio] = partes;
  if (dias > 30) {
    return `${mes}/${anio.slice(2)}`;
  }
  return `${dia}/${mes}`;
}

function diasEntre(fechaA: string, fechaB: string): number {
  const a = Date.parse(`${fechaA.slice(0, 10)}T00:00:00Z`);
  const b = Date.parse(`${fechaB.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(a) || Number.isNaN(b)) {
    return 0;
  }
  return Math.abs(b - a) / 86400000;
}

export default function GraficoEvolucion({
  alimento,
  dias,
  datos,
  cargando,
  error,
  onReintentar,
}: Props) {
  const idBase = useId();
  const tituloId = `${idBase}-titulo`;
  const positivo = (valor: number | null): number | null => (
    valor !== null && Number.isFinite(valor) && valor > 0 ? valor : null
  );
  const puntosValidos: PuntoValido[] = [...(datos?.puntos ?? [])]
    .map((p) => ({
      ...p,
      precio_min: positivo(p.precio_min),
      precio_max: positivo(p.precio_max),
    }))
    .filter((p) => p.precio_min !== null || p.precio_max !== null)
    .sort((a, b) => a.fecha.localeCompare(b.fecha));
  const unidad = puntosValidos.find((p) => p.unidad)?.unidad ?? "kg";
  const etiquetaUnidad = unidad === "L" ? "S/ por litro" : "S/ por kg";

  const valores = puntosValidos.flatMap((p) => {
    const lista: number[] = [];
    if (p.precio_min !== null) {
      lista.push(p.precio_min);
    }
    if (p.precio_max !== null) {
      lista.push(p.precio_max);
    }
    return lista;
  });

  const minimo = valores.length > 0 ? Math.min(...valores) : 0;
  const maximo = valores.length > 0 ? Math.max(...valores) : 1;
  const rango = maximo - minimo;
  const relleno = rango > 0
    ? Math.max(rango * 0.18, maximo * 0.04)
    : Math.max(1, minimo * 0.08);
  const dominioMin = Math.max(0, minimo - relleno);
  const dominioMax = maximo + relleno;
  const ultimoPunto = puntosValidos[puntosValidos.length - 1] ?? null;
  const ancho = 640;
  const alto = 300;
  const margen = { arriba: 24, derecha: 18, abajo: 48, izquierda: 58 };
  const anchoUtil = ancho - margen.izquierda - margen.derecha;
  const altoUtil = alto - margen.arriba - margen.abajo;

  function x(indice: number): number {
    if (puntosValidos.length <= 1) {
      return margen.izquierda + anchoUtil / 2;
    }
    return margen.izquierda +
      (indice / (puntosValidos.length - 1)) * anchoUtil;
  }

  function y(valor: number): number {
    if (dominioMax === dominioMin) {
      return margen.arriba + altoUtil / 2;
    }
    return margen.arriba +
      ((dominioMax - valor) / (dominioMax - dominioMin)) * altoUtil;
  }

  const linea = puntosValidos
    .map((p, indice) =>
      p.precio_min === null ? null : { x: x(indice), y: y(p.precio_min) }
    )
    .filter((p): p is { x: number; y: number } => p !== null);
  const lineaPath = linea
    .map((p, indice) => `${indice === 0 ? "M" : "L"} ${p.x} ${p.y}`)
    .join(" ");

  const marcasY = [0, 1, 2, 3, 4].map((paso) => {
    const valor = dominioMin + ((dominioMax - dominioMin) * paso) / 4;
    return { valor, y: y(valor) };
  });

  const maxEtiquetasX = 6;
  const indicesEtiquetas: number[] = [];
  if (puntosValidos.length > 0) {
    if (puntosValidos.length <= maxEtiquetasX) {
      for (let i = 0; i < puntosValidos.length; i += 1) {
        indicesEtiquetas.push(i);
      }
    } else {
      for (let i = 0; i < maxEtiquetasX; i += 1) {
        const indice = Math.round(
          (i * (puntosValidos.length - 1)) / (maxEtiquetasX - 1)
        );
        if (!indicesEtiquetas.includes(indice)) {
          indicesEtiquetas.push(indice);
        }
      }
    }
  }

  const primeraFecha = puntosValidos[0]?.fecha ?? null;
  const ultimaFecha = puntosValidos[puntosValidos.length - 1]?.fecha ?? null;
  const coberturaParcial = Boolean(
    primeraFecha &&
    ultimaFecha &&
    dias > 1 &&
    diasEntre(primeraFecha, ultimaFecha) < dias - 1
  );

  return (
    <section className="tarjeta grafico-caja" aria-labelledby={tituloId}>
      <div className="seccion-encabezado">
        <h2 id={tituloId}>Evolucion de precios</h2>
        <p className="texto-s texto-suave">
          {alimento
            ? `${alimento} · ultimos ${dias} dias`
            : "Selecciona un alimento para ver su serie diaria."}
        </p>
      </div>

      {!alimento && (
        <p className="estado-vacio">
          Selecciona un alimento en la tabla para ver su evolucion de precios.
        </p>
      )}

      {alimento && cargando && (
        <div
          className="esqueleto"
          aria-busy="true"
          role="status"
          aria-live="polite"
        >
          <p className="sr-only">Cargando historia de {alimento}...</p>
          <div className="esqueleto-linea esqueleto-linea-corta" aria-hidden="true" />
          <div className="esqueleto-bloque esqueleto-alto" aria-hidden="true" />
        </div>
      )}

      {alimento && !cargando && error && (
        <div className="aviso aviso-error" role="alert">
          <p>{error}</p>
          <div>
            <button
              type="button"
              className="boton boton-secundario"
              onClick={onReintentar}
            >
              Reintentar
            </button>
          </div>
        </div>
      )}

      {alimento && !cargando && !error && datos && puntosValidos.length === 0 && (
        <p className="estado-vacio">
          Sin historia disponible para {alimento} en los ultimos {dias} dias.
          La serie se completa con cada corrida diaria de ingesta.
        </p>
      )}

      {alimento && !cargando && !error && puntosValidos.length > 0 && (
        <>
          {coberturaParcial && primeraFecha && (
            <p className="aviso aviso-advertencia" role="status">
              Cobertura parcial: datos desde {primeraFecha}.
            </p>
          )}

          <div className="grafico-resumen" aria-label="Resumen del periodo">
            <div className="grafico-metrica">
              <span>Precio minimo</span>
              <strong>{formatearSoles(minimo, unidad)}</strong>
            </div>
            <div className="grafico-metrica">
              <span>Precio maximo</span>
              <strong>{formatearSoles(maximo, unidad)}</strong>
            </div>
            <div className="grafico-metrica">
              <span>Ultimo minimo</span>
              <strong>
                {ultimoPunto?.precio_min !== null &&
                ultimoPunto?.precio_min !== undefined
                  ? formatearSoles(ultimoPunto.precio_min, unidad)
                  : "-"}
              </strong>
            </div>
          </div>

          <svg
            className="grafico-svg"
            viewBox={`0 0 ${ancho} ${alto}`}
            role="img"
            aria-label={`Evolucion del precio minimo y rango minimo maximo de ${alimento} en ${etiquetaUnidad} en los ultimos ${dias} dias`}
          >
            <title>
              Evolucion de precios de {alimento} en {etiquetaUnidad} en los ultimos {dias} dias
            </title>

            {marcasY.map((marca) => (
              <g key={marca.valor}>
                <line
                  className="grafico-rejilla"
                  x1={margen.izquierda}
                  x2={ancho - margen.derecha}
                  y1={marca.y}
                  y2={marca.y}
                />
                <text
                  x={margen.izquierda - 8}
                  y={marca.y + 4}
                  textAnchor="end"
                >
                  {formatearSoles(marca.valor, unidad)}
                </text>
              </g>
            ))}

            <line
              className="grafico-eje"
              x1={margen.izquierda}
              x2={margen.izquierda}
              y1={margen.arriba}
              y2={alto - margen.abajo}
            />
            <line
              className="grafico-eje"
              x1={margen.izquierda}
              x2={ancho - margen.derecha}
              y1={alto - margen.abajo}
              y2={alto - margen.abajo}
            />

            {puntosValidos.map((p, indice) => {
              if (p.precio_min === null || p.precio_max === null) {
                return null;
              }
              const anchoBarra = Math.min(
                18,
                Math.max(4, (anchoUtil / Math.max(1, puntosValidos.length)) * 0.32)
              );
              const yMax = y(Math.max(p.precio_min, p.precio_max));
              const yMin = y(Math.min(p.precio_min, p.precio_max));
              return (
                <rect
                  key={`barra-${p.fecha}`}
                  className="grafico-barra"
                  x={x(indice) - anchoBarra / 2}
                  y={yMax}
                  width={anchoBarra}
                  height={Math.max(1, yMin - yMax)}
                  rx={2}
                >
                  <title>
                    {`${p.fecha}: rango ${formatearSoles(p.precio_min, p.unidad ?? unidad)} - ${formatearSoles(p.precio_max, p.unidad ?? unidad)}${p.fuente ? ` (${p.fuente})` : ""}`}
                  </title>
                </rect>
              );
            })}

            {lineaPath && (
              <path className="grafico-linea" d={lineaPath} />
            )}

            {puntosValidos.map((p, indice) => {
              if (p.precio_min === null) {
                return null;
              }
              return (
                <circle
                  key={`punto-${p.fecha}`}
                  className="grafico-punto"
                  cx={x(indice)}
                  cy={y(p.precio_min)}
                  r={3.5}
                >
                  <title>
                    {`${p.fecha}: minimo ${formatearSoles(p.precio_min, p.unidad ?? unidad)}${p.fuente ? ` (${p.fuente})` : ""}`}
                  </title>
                </circle>
              );
            })}

            {indicesEtiquetas.map((indice) => (
              <text
                key={`etiqueta-${puntosValidos[indice].fecha}`}
                x={x(indice)}
                y={alto - margen.abajo + 20}
                textAnchor="middle"
              >
                {fechaCorta(puntosValidos[indice].fecha, dias)}
              </text>
            ))}
          </svg>

          <table className="sr-only">
            <caption>
              Serie diaria de precios de {alimento} en {etiquetaUnidad} en los ultimos {dias} dias
            </caption>
            <thead>
              <tr>
                <th scope="col">Fecha</th>
                <th scope="col">Precio minimo</th>
                <th scope="col">Precio maximo</th>
                <th scope="col">Mediana</th>
                <th scope="col">Unidad</th>
                <th scope="col">Fuente</th>
              </tr>
            </thead>
            <tbody>
              {puntosValidos.map((p) => (
                <tr key={p.fecha}>
                  <td>{p.fecha}</td>
                  <td>
                    {p.precio_min === null
                      ? "Sin dato"
                      : formatearSoles(p.precio_min, p.unidad ?? unidad)}
                  </td>
                  <td>
                    {p.precio_max === null
                      ? "Sin dato"
                      : formatearSoles(p.precio_max, p.unidad ?? unidad)}
                  </td>
                  <td>
                    {p.precio_mediana === null
                      ? "Sin dato"
                      : formatearSoles(p.precio_mediana, p.unidad ?? unidad)}
                  </td>
                  <td>{p.unidad === "L" ? "L" : "kg"}</td>
                  <td>{p.fuente || "Sin dato"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
