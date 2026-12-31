"use client";

import { useEffect, useId, useState } from "react";

import type { AlimentoPlan } from "./CanastaVista";
import { etiquetaTienda } from "../lib/tiendas";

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
  alimentos?: AlimentoPlan[];
  nota?: string;
  onReintentarNarrativa: () => void;
  reintentando: boolean;
};

function formatearGramos(valor: number): string {
  return `${valor.toLocaleString("es-PE", {
    maximumFractionDigits: 1,
  })} g (crudo)`;
}

function soles(valor: number): string {
  return `S/ ${valor.toFixed(2)}`;
}

export default function MenuSemanal({
  menu,
  alimentos = [],
  nota = "",
  onReintentarNarrativa,
  reintentando,
}: Props) {
  const idBase = useId();
  const tituloId = `${idBase}-titulo`;
  const [diaActivo, setDiaActivo] = useState(0);
  const dias = (menu?.dias ?? []).filter(
    (dia) => Array.isArray(dia.comidas) && dia.comidas.length > 0
  );
  const sinNarrativa = dias.length === 0;

  useEffect(() => {
    setDiaActivo(0);
  }, [menu]);

  const diaSeleccionado = dias[Math.min(diaActivo, Math.max(0, dias.length - 1))];
  const recetas = menu?.recetas_sugeridas ?? [];
  const porNombre = new Map(alimentos.map((alimento) => [
    alimento.nombre,
    alimento,
  ]));
  const notaAplicada = nota.trim();

  function detalleIngrediente(nombre: string, cantidad: number) {
    const alimento = porNombre.get(nombre);
    if (!alimento) {
      return null;
    }
    const precioKg = alimento.precio_kg ??
      (typeof alimento.precio_por_gramo === "number"
        ? alimento.precio_por_gramo * 1000
        : null);
    const precioGramo = typeof alimento.precio_por_gramo === "number"
      ? alimento.precio_por_gramo
      : (precioKg !== null ? precioKg / 1000 : null);
    const costoPorcion = precioGramo !== null
      ? cantidad * precioGramo
      : null;
    return [
      precioKg !== null ? `${soles(precioKg)}/kg` : null,
      costoPorcion !== null ? `porcion ${soles(costoPorcion)}` : null,
      etiquetaTienda(alimento.fuente),
    ].filter(Boolean).join(" · ");
  }

  return (
    <section className="tarjeta" aria-labelledby={tituloId}>
      <div className="seccion-encabezado">
        <h2 id={tituloId}>Menu semanal</h2>
        <p className="texto-s texto-suave">
          Preparaciones armadas solo con los ingredientes y gramos de la
          canasta. Todos los gramos son peso en crudo (antes de cocinar).
          Cada ingrediente muestra su precio por kg, el costo de la porcion
          diaria y la tienda del precio minimo registrado.
        </p>
        {notaAplicada && (
          <p className="texto-s texto-suave">
            Indicacion aplicada al menu: {notaAplicada}
          </p>
        )}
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
          {diaSeleccionado && (
            <section
              className="dialogo-dia"
              aria-label={`Dia ${Math.min(diaActivo, dias.length - 1) + 1}`}
            >
              <h3>
                Dia {Math.min(diaActivo, dias.length - 1) + 1} de {dias.length}
              </h3>
              <ul className="dialogo-comidas">
                {(diaSeleccionado.comidas ?? []).map((comida, indiceComida) => {
                  const ingredientes = Object.entries(comida.ingredientes ?? {});
                  return (
                    <li
                      className="comida-tarjeta"
                      key={`comida-${indiceComida + 1}`}
                    >
                      <h4>{comida.nombre ?? `Comida ${indiceComida + 1}`}</h4>
                      {ingredientes.length > 0 ? (
                        <ul
                          className="lista-ingredientes"
                          aria-label="Ingredientes y gramos en crudo"
                        >
                          {ingredientes.map(([nombre, cantidad]) => {
                            const detalle = detalleIngrediente(nombre, cantidad);
                            return (
                              <li key={nombre}>
                                <strong>{nombre}</strong>{" "}
                                {formatearGramos(cantidad)}
                                {detalle && (
                                  <span className="ingrediente-detalle">
                                    {detalle}
                                  </span>
                                )}
                              </li>
                            );
                          })}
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
          )}
          <nav className="menu-dias-mosaico" aria-label="Elegir dia del menu">
            {dias.map((_, indice) => (
              <button
                key={`dia-boton-${indice + 1}`}
                type="button"
                className="menu-dia-boton"
                aria-pressed={indice === Math.min(diaActivo, dias.length - 1)}
                aria-label={`Ver dia ${indice + 1}`}
                onClick={() => setDiaActivo(indice)}
              >
                {indice + 1}
              </button>
            ))}
          </nav>
          {menu?.nota && <p className="texto-s texto-suave">{menu.nota}</p>}
        </div>
      )}
    </section>
  );
}
