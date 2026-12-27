"use client";

import { useId } from "react";

import type { Alternativa, PlanCanasta } from "./CanastaVista";

type Props = {
  plan: PlanCanasta;
  onUsar: (indiceCompleto: number) => void;
  cargando: boolean;
  indiceCargando: number | null;
};

function soles(valor: number | null | undefined): string {
  if (valor === null || valor === undefined || Number.isNaN(valor)) {
    return "—";
  }
  return `S/ ${valor.toFixed(2)}`;
}

function nombres(alimentos: Alternativa["alimentos"]): string[] {
  return (alimentos ?? []).map((alimento) => alimento.nombre);
}

export default function Alternativas({
  plan,
  onUsar,
  cargando,
  indiceCargando,
}: Props) {
  const idBase = useId();
  const tituloId = `${idBase}-titulo`;
  const alternativas = plan.alternativas ?? [];
  const narrada = plan.narrada ?? 0;
  const nombresElegida = new Set(nombres(plan.alimentos));

  return (
    <section className="tarjeta" aria-labelledby={tituloId}>
      <div className="seccion-encabezado">
        <h2 id={tituloId}>Otras canastas dentro del margen</h2>
        <p className="texto-s texto-suave">
          Alternativas deterministas de hasta 10 % por encima del costo minimo
          que cumplen las mismas metas y topes de seguridad.
        </p>
      </div>

      {alternativas.length === 0 ? (
        <p className="estado-vacio">
          No hay otras canastas disponibles para este plan.
        </p>
      ) : (
        <div className="alternativas-rejilla">
          {alternativas.map((alternativa, indiceLista) => {
            const indiceCompleto =
              indiceLista < narrada ? indiceLista : indiceLista + 1;
            const nombresAlternativa = nombres(alternativa.alimentos);
            const conjuntoAlternativa = new Set(nombresAlternativa);
            const entran = nombresAlternativa.filter(
              (nombre) => !nombresElegida.has(nombre)
            );
            const salen = [...nombresElegida].filter(
              (nombre) => !conjuntoAlternativa.has(nombre)
            );
            const cargandoEsta = cargando && indiceCargando === indiceCompleto;
            return (
              <article
                className="tarjeta-alternativa"
                key={`alternativa-${indiceCompleto}`}
                aria-label={`Alternativa ${indiceCompleto + 1}`}
              >
                <div className="seccion-encabezado">
                  <h3>Alternativa {indiceCompleto + 1}</h3>
                  <p className="texto-s texto-suave">
                    {nombresAlternativa.length} alimentos · costo total{" "}
                    {soles(alternativa.costo_total)} · alimentos{" "}
                    {soles(alternativa.costo_alimentos)}
                  </p>
                </div>

                {entran.length === 0 && salen.length === 0 ? (
                  <p className="texto-s texto-suave">
                    Usa los mismos alimentos con otras cantidades.
                  </p>
                ) : (
                  <dl className="datos-lista">
                    {entran.length > 0 && (
                      <div className="dato">
                        <dt>Entran</dt>
                        <dd>{entran.join(", ")}</dd>
                      </div>
                    )}
                    {salen.length > 0 && (
                      <div className="dato">
                        <dt>Salen</dt>
                        <dd>{salen.join(", ")}</dd>
                      </div>
                    )}
                  </dl>
                )}

                <div className="acciones">
                  <button
                    type="button"
                    className="boton boton-primario"
                    onClick={() => onUsar(indiceCompleto)}
                    disabled={cargando}
                  >
                    {cargandoEsta ? "Preparando menu..." : "Usar esta canasta"}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
