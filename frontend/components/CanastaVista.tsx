"use client";

import { useId } from "react";

import type { MenuDatos } from "./MenuSemanal";
import { etiquetaTienda } from "../lib/tiendas";

export type AlimentoPlan = {
  nombre: string;
  gramos: number;
  costo: number;
  kcal_aporte?: number;
  grupo?: string;
  fecha_precio?: string | null;
  edad_precio?: number | null;
  precio_kg?: number | null;
  precio_por_gramo?: number;
  fuente?: string | null;
};

export type Alternativa = {
  estado: string;
  objetivo?: string;
  objetivos?: string[];
  costo_alimentos?: number | null;
  costo_total?: number | null;
  margen_abarrote?: number | null;
  alimentos?: AlimentoPlan[];
  nutrientes?: Record<string, number>;
};

export type PlanCanasta = {
  estado: string;
  objetivo?: string;
  objetivos?: string[];
  base_peso?: string;
  costo_alimentos?: number | null;
  costo_total?: number | null;
  margen_abarrote?: number | null;
  alimentos?: AlimentoPlan[];
  nutrientes?: Record<string, number>;
  menu?: MenuDatos | null;
  alternativas?: Alternativa[];
  todas?: Alternativa[];
  narrada?: number;
  rango_costo?: { min: number; max: number } | null;
  excluidos?: string[];
  clamps?: string[];
  edad_datos?: number | null;
  aviso_datos?: string | null;
  mensaje?: string;
  conflicto?: {
    metas?: unknown;
    objetivo?: string;
  };
  nota_hash?: string;
  ranuras_sin_candidatos?: string[];
  cobertura_micronutrientes?: Record<string, number>;
  nutrientes_relajados?: string[];
};

const NUTRIENTES_VISIBLES: { clave: string; etiqueta: string; unidad: string }[] = [
  { clave: "kcal", etiqueta: "Energia", unidad: "kcal" },
  { clave: "proteina", etiqueta: "Proteina", unidad: "g" },
  { clave: "grasa", etiqueta: "Grasa", unidad: "g" },
  { clave: "carbohidrato", etiqueta: "Carbohidrato", unidad: "g" },
  { clave: "hierro", etiqueta: "Hierro", unidad: "mg" },
  { clave: "calcio", etiqueta: "Calcio", unidad: "mg" },
  { clave: "vitamina_a", etiqueta: "Vitamina A", unidad: "mcg" },
  { clave: "vitamina_c", etiqueta: "Vitamina C", unidad: "mg" },
];

function soles(valor: number | null | undefined): string {
  if (valor === null || valor === undefined || Number.isNaN(valor)) {
    return "—";
  }
  return `S/ ${valor.toFixed(2)}`;
}

function numero(valor: number, decimales = 1): string {
  return valor.toLocaleString("es-PE", {
    minimumFractionDigits: 0,
    maximumFractionDigits: decimales,
  });
}

function gramos(valor: number): string {
  return `${numero(valor, 1)} g`;
}

export default function CanastaVista({ plan }: { plan: PlanCanasta }) {
  const idBase = useId();
  const tituloId = `${idBase}-titulo`;
  const alimentos = plan.alimentos ?? [];
  const rango = plan.rango_costo;
  const totalKcalAporte = alimentos.reduce(
    (acumulado, alimento) => acumulado + (alimento.kcal_aporte ?? 0),
    0
  );
  const nutrients = Object.entries(plan.nutrientes ?? {});

  return (
    <section className="panel-resultado" aria-labelledby={tituloId}>
      <div className="tarjeta">
        <div className="seccion-encabezado">
          <h2 id={tituloId}>Canasta semanal</h2>
          <p className="texto-s texto-suave">
            {plan.objetivo
              ? `Objetivo aplicado: ${plan.objetivo}`
              : "Composicion calculada por el optimizador."}
          </p>
        </div>

        <dl className="datos-lista">
          <div className="dato">
            <dt>Rango de gasto semanal</dt>
            <dd>
              {rango ? `${soles(rango.min)} a ${soles(rango.max)}` : "—"}
            </dd>
          </div>
          <div className="dato">
            <dt>Costo de alimentos</dt>
            <dd>{soles(plan.costo_alimentos)}</dd>
          </div>
          <div className="dato">
            <dt>Costo total estimado</dt>
            <dd>{soles(plan.costo_total)}</dd>
          </div>
          <div className="dato">
            <dt>Margen de abarrotes</dt>
            <dd>{soles(plan.margen_abarrote)}</dd>
          </div>
        </dl>
      </div>

      <div className="tarjeta">
        <div className="seccion-encabezado">
          <h2>Lista de compras</h2>
          <p className="texto-s texto-suave">
            Gramos en crudo (peso comprado antes de cocinar), costo y aporte
            calorico por alimento seleccionado por el optimizador.
          </p>
        </div>

        {alimentos.length === 0 ? (
          <p className="estado-vacio">La canasta no tiene alimentos.</p>
        ) : (
          <div
            className="tabla-envoltura"
            role="region"
            aria-label="Lista de compras de la canasta"
            tabIndex={0}
          >
            <table>
              <caption className="sr-only">
                Alimentos de la canasta con gramos en crudo, costo y aporte
                calorico
              </caption>
              <thead>
                <tr>
                  <th scope="col">Alimento</th>
                  <th scope="col" className="th-numerica">
                    Gramos (crudo)
                  </th>
                  <th scope="col">Tienda</th>
                  <th scope="col" className="th-numerica">
                    Precio/kg
                  </th>
                  <th scope="col" className="th-numerica">
                    Antiguedad
                  </th>
                  <th scope="col" className="th-numerica">
                    Costo
                  </th>
                  <th scope="col" className="th-numerica">
                    kcal
                  </th>
                </tr>
              </thead>
              <tbody>
                {alimentos.map((alimento) => (
                  <tr key={alimento.nombre}>
                    <td>{alimento.nombre}</td>
                    <td className="celda-numerica">
                      {gramos(alimento.gramos)}
                    </td>
                    <td>{etiquetaTienda(alimento.fuente)}</td>
                    <td className="celda-numerica">
                      {typeof alimento.precio_kg === "number"
                        ? `${soles(alimento.precio_kg)}/kg`
                        : "-"}
                    </td>
                    <td className="celda-numerica">
                      {typeof alimento.edad_precio === "number"
                        ? alimento.edad_precio === 0
                          ? "Hoy"
                          : `Hace ${alimento.edad_precio} dias`
                        : "?"}
                    </td>
                    <td className="celda-numerica">
                      {soles(alimento.costo)}
                    </td>
                    <td className="celda-numerica">
                      {alimento.kcal_aporte === undefined
                        ? "-"
                        : `${numero(alimento.kcal_aporte, 1)} kcal`}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">Total</th>
                  <td className="celda-numerica">
                    {gramos(
                      alimentos.reduce(
                        (acumulado, alimento) =>
                          acumulado + alimento.gramos,
                        0
                      )
                    )}
                  </td>
                  <td className="celda-numerica">-</td>
                  <td className="celda-numerica">-</td>
                  <td className="celda-numerica">?</td>
                  <td className="celda-numerica">
                    {soles(plan.costo_alimentos)}
                  </td>
                  <td className="celda-numerica">
                    {numero(totalKcalAporte, 1)} kcal
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}
      </div>

      {nutrients.length > 0 && (
        <div className="tarjeta">
          <div className="seccion-encabezado">
            <h2>Aporte nutricional de la canasta</h2>
            <p className="texto-s texto-suave">
              Totales semanales del horizonte evaluado, calculados por el
              optimizador con el peso en crudo y la parte comestible del
              catalogo.
            </p>
          </div>
          <dl className="datos-lista">
            {NUTRIENTES_VISIBLES.map(({ clave, etiqueta, unidad }) => {
              const valor = plan.nutrientes?.[clave];
              if (valor === undefined) {
                return null;
              }
              return (
                <div className="dato" key={clave}>
                  <dt>{etiqueta}</dt>
                  <dd>
                    {numero(valor, 1)} {unidad}
                  </dd>
                </div>
              );
            })}
          </dl>
        </div>
      )}

      {(plan.clamps ?? []).length > 0 && (
        <div className="aviso">
          <p>Ajustes aplicados por el validador:</p>
          <ul className="lista-simple">
            {(plan.clamps ?? []).map((ajuste) => (
              <li key={ajuste}>{ajuste}</li>
            ))}
          </ul>
        </div>
      )}

      {(plan.ranuras_sin_candidatos ?? []).length > 0 && (
        <div className="aviso aviso-advertencia" role="status">
          <p>
            Ranuras sin candidatos disponibles:{" "}
            {(plan.ranuras_sin_candidatos ?? []).join(", ")}.
          </p>
        </div>
      )}

      {(plan.nutrientes_relajados ?? []).length > 0 && (
        <div className="aviso aviso-advertencia" role="status">
          <p>
            Con los objetivos elegidos no se alcanzo el 90 % de estos
            micronutrientes; se priorizo la mayor cobertura posible:
          </p>
          <ul className="lista-simple">
            {(plan.nutrientes_relajados ?? []).map((nutriente) => {
              const cobertura =
                plan.cobertura_micronutrientes?.[nutriente];
              const etiqueta =
                NUTRIENTES_VISIBLES.find((item) => item.clave === nutriente)
                  ?.etiqueta ?? nutriente;
              return (
                <li key={nutriente}>
                  {etiqueta}:{" "}
                  {typeof cobertura === "number"
                    ? `${Math.round(cobertura * 100)} % del requerimiento`
                    : "cobertura parcial"}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {(plan.excluidos ?? []).length > 0 && (
        <div className="tarjeta">
          <h2>Alimentos excluidos</h2>
          <p className="texto-s texto-suave">
            Excluidos por falta de precio, composicion incompleta o unidad
            de precio no convertible a gramos.
          </p>
          <ul className="chips">
            {(plan.excluidos ?? []).map((alimento) => (
              <li className="chip" key={alimento}>
                {alimento}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
