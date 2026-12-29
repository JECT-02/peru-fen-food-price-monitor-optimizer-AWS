"use client";

import { useId } from "react";

export type MenuComida = {
  nombre?: string;
  ingredientes?: Record<string, number>;
  pasos?: string[];
};

export type MenuDia = {
  comidas?: MenuComida[];
};

export type MenuDatos = {
  dias?: MenuDia[];
  nota?: string;
  recetas_sugeridas?: string[];
};

type Props = {
  menu: MenuDatos | null | undefined;
  onReintentarNarrativa: () => void;
  reintentando: boolean;
};

function formatearGramos(valor: number): string {
  return `${valor.toLocaleString("es-PE", {
    maximumFractionDigits: 1,
  })} g (crudo)`;
}

export default function MenuSemanal({
  menu,
  onReintentarNarrativa,
  reintentando,
}: Props) {
  const idBase = useId();
  const tituloId = `${idBase}-titulo`;
  const dias = (menu?.dias ?? []).filter(
    (dia) => Array.isArray(dia.comidas) && dia.comidas.length > 0
  );
  const sinNarrativa = dias.length === 0;
  const recetas = menu?.recetas_sugeridas ?? [];

  return (
    <section className="tarjeta" aria-labelledby={tituloId}>
      <div className="seccion-encabezado">
        <h2 id={tituloId}>Menu semanal</h2>
        <p className="texto-s texto-suave">
          Preparaciones armadas solo con los ingredientes y gramos de la
          canasta. Todos los gramos son peso en crudo (antes de cocinar).
        </p>
      </div>

      {sinNarrativa ? (
        <div className="panel-resultado">
          <p className="estado-vacio">
            {menu?.nota
              ? menu.nota
              : "El plan viene sin narrativa de menu para esta canasta."}
          </p>
          {recetas.length > 0 && (
            <div>
              <h3>Recetas sugeridas</h3>
              <ul className="lista-simple">
                {recetas.map((receta) => (
                  <li key={receta}>{receta}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="acciones">
            <button
              type="button"
              className="boton boton-primario"
              onClick={onReintentarNarrativa}
              disabled={reintentando}
            >
              {reintentando ? "Reintentando..." : "Reintentar narrativa"}
            </button>
            {reintentando && (
              <p className="texto-s texto-suave" role="status">
                Redactando el menu con el optimizador y el validador...
              </p>
            )}
          </div>
        </div>
      ) : (
        <div className="panel-resultado">
          {dias.map((dia, indiceDia) => (
            <section
              className="dialogo-dia"
              key={`dia-${indiceDia + 1}`}
              aria-label={`Dia ${indiceDia + 1}`}
            >
              <h3>Dia {indiceDia + 1}</h3>
              <ul className="dialogo-comidas">
                {(dia.comidas ?? []).map((comida, indiceComida) => {
                  const ingredientes = Object.entries(comida.ingredientes ?? {});
                  return (
                    <li
                      className="comida-tarjeta"
                      key={`comida-${indiceDia + 1}-${indiceComida + 1}`}
                    >
                      <h4>{comida.nombre ?? `Comida ${indiceComida + 1}`}</h4>
                      {ingredientes.length > 0 ? (
                        <ul
                          className="lista-ingredientes"
                          aria-label="Ingredientes y gramos en crudo"
                        >
                          {ingredientes.map(([nombre, cantidad]) => (
                            <li key={nombre}>
                              <strong>{nombre}</strong>{" "}
                              {formatearGramos(cantidad)}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="texto-xs texto-suave">
                          Sin ingredientes declarados.
                        </p>
                      )}
                      {Array.isArray(comida.pasos) &&
                        comida.pasos.length > 0 && (
                          <ol className="lista-pasos">
                            {comida.pasos.map((paso, indicePaso) => (
                              <li key={`paso-${indicePaso + 1}`}>{paso}</li>
                            ))}
                          </ol>
                        )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
          {menu?.nota && <p className="texto-s texto-suave">{menu.nota}</p>}
        </div>
      )}
    </section>
  );
}
