"use client";

import { useId, useState } from "react";

const PAGE_SIZE = 10;

export type Precio = {
  alimento: string;
  grupo: string | null;
  precio_min: number | null;
  precio_max: number | null;
  precio_mediana: number | null;
  unidad?: string | null;
  cambio_7d: number | null;
  alerta_salto?: boolean;
  fecha: string;
  fuente: string;
};

export type FrescuraDatos = {
  fecha: string;
  edad_dias: number;
};

export type DatosPrecios = {
  version_datos: string | null;
  edad_datos_dias: number | null;
  frescura_por_fuente: Record<string, FrescuraDatos>;
  precios: Precio[];
};

type CampoOrden =
  | "alimento"
  | "precio_min"
  | "precio_max"
  | "precio_mediana"
  | "cambio_7d";

type Orden = {
  campo: CampoOrden;
  direccion: "asc" | "desc";
};

type Props = {
  precios: Precio[];
  seleccionado: string | null;
  onSeleccionar: (alimento: string) => void;
};

export function formatearSoles(valor: number | null | undefined): string {
  if (valor === null || valor === undefined || Number.isNaN(valor)) {
    return "—";
  }
  return `S/ ${valor.toFixed(2)}`;
}

function formatearCambio(valor: number | null): string {
  if (valor === null || Number.isNaN(valor)) {
    return "—";
  }
  const porcentaje = valor * 100;
  const signo = porcentaje > 0 ? "+" : "";
  return `${signo}${porcentaje.toFixed(2)} %`;
}

function claseCambio(valor: number | null): string {
  if (valor === null || valor === 0) {
    return "variacion-neutra";
  }
  return valor > 0 ? "variacion-alza" : "variacion-baja";
}

function valorOrdenable(p: Precio, campo: CampoOrden): number | string | null {
  if (campo === "alimento") {
    return p.alimento;
  }
  if (campo === "cambio_7d") {
    return p.cambio_7d === null ? null : Math.abs(p.cambio_7d);
  }
  return p[campo];
}

function comparar(a: Precio, b: Precio, orden: Orden): number {
  const va = valorOrdenable(a, orden.campo);
  const vb = valorOrdenable(b, orden.campo);
  if (va === null && vb === null) {
    return 0;
  }
  if (va === null) {
    return 1;
  }
  if (vb === null) {
    return -1;
  }
  let resultado: number;
  if (typeof va === "string" && typeof vb === "string") {
    resultado = va.localeCompare(vb, "es");
  } else {
    resultado = Number(va) - Number(vb);
  }
  return orden.direccion === "asc" ? resultado : -resultado;
}

function etiquetaOrden(
  campo: CampoOrden,
  orden: Orden
): "ascending" | "descending" | undefined {
  if (orden.campo !== campo) {
    return undefined;
  }
  return orden.direccion === "asc" ? "ascending" : "descending";
}

export default function TablaPrecios({
  precios,
  seleccionado,
  onSeleccionar,
}: Props) {
  const idBase = useId();
  const [consulta, setConsulta] = useState("");
  const [pagina, setPagina] = useState(0);
  const [orden, setOrden] = useState<Orden>({
    campo: "cambio_7d",
    direccion: "desc",
  });
  const tituloId = `${idBase}-titulo`;
  const buscarId = `${idBase}-buscar`;

  const termino = consulta.trim().toLocaleLowerCase("es");
  const filtrados = precios.filter((p) => {
    if (!termino) {
      return true;
    }
    const nombre = p.alimento.toLocaleLowerCase("es");
    const grupo = (p.grupo ?? "").toLocaleLowerCase("es");
    return nombre.includes(termino) || grupo.includes(termino);
  });
  const ordenados = [...filtrados].sort((a, b) => comparar(a, b, orden));
  const totalPaginas = Math.max(1, Math.ceil(ordenados.length / PAGE_SIZE));
  const paginaEfectiva = Math.min(pagina, totalPaginas - 1);
  const inicio = paginaEfectiva * PAGE_SIZE;
  const visibles = ordenados.slice(inicio, inicio + PAGE_SIZE);

  function cambiarOrden(campo: CampoOrden) {
    setPagina(0);
    setOrden((previo) =>
      previo.campo === campo
        ? { campo, direccion: previo.direccion === "asc" ? "desc" : "asc" }
        : { campo, direccion: campo === "alimento" ? "asc" : "desc" }
    );
  }

  function encabezado(campo: CampoOrden, texto: string, numerica: boolean) {
    const activo = orden.campo === campo;
    return (
      <th
        scope="col"
        className={numerica ? "th-numerica" : undefined}
        aria-sort={etiquetaOrden(campo, orden)}
      >
        <button
          type="button"
          className="encabezado-ordenable"
          aria-description="Ordenable"
          onClick={() => cambiarOrden(campo)}
        >
          {texto}
          {activo && (
            <span className="indicador-orden" aria-hidden="true">
              {orden.direccion === "asc" ? "↑" : "↓"}
            </span>
          )}
        </button>
      </th>
    );
  }

  return (
    <section className="tarjeta" aria-labelledby={tituloId}>
      <div className="seccion-encabezado">
        <h2 id={tituloId}>Precios por alimento</h2>
        <p className="texto-s texto-suave">
          Precio por kg o litro. Ordena por columna y selecciona una fila para
          ver su evolucion.
        </p>
      </div>

      <div className="tabla-herramientas">
        <div className="campo">
          <label htmlFor={buscarId}>Buscar alimento</label>
          <input
            id={buscarId}
            type="search"
            value={consulta}
            onChange={(evento) => {
              setConsulta(evento.target.value);
              setPagina(0);
            }}
            placeholder="Ej. arroz, pollo, lacteos"
            autoComplete="off"
          />
        </div>
        <p className="texto-xs texto-suave" role="status">
          Mostrando {ordenados.length === 0 ? 0 : inicio + 1}
          {"\u2013"}
          {Math.min(inicio + PAGE_SIZE, ordenados.length)} de{" "}
          {ordenados.length} alimentos (pagina {paginaEfectiva + 1} de{" "}
          {totalPaginas}).
        </p>
      </div>

      {ordenados.length === 0 ? (
        <p className="estado-vacio">
          No hay alimentos que coincidan con la busqueda.
        </p>
      ) : (
        <div
          className="tabla-envoltura"
          role="region"
          aria-labelledby={tituloId}
          tabIndex={0}
        >
          <table className="tabla-precios">
            <caption className="sr-only">
              Precios diarios por alimento en Lima, con precio minimo, maximo,
              mediana, unidad, cambio semanal, fecha, tienda y alerta de salto.
            </caption>
            <thead>
              <tr>
                {encabezado("alimento", "Producto", false)}
                {encabezado("precio_min", "Min", true)}
                {encabezado("precio_max", "Max", true)}
                {encabezado("precio_mediana", "Mediana", true)}
                <th scope="col">Unidad</th>
                {encabezado("cambio_7d", "Cambio 7d", true)}
                <th scope="col">Fecha</th>
                <th scope="col">Tienda</th>
              </tr>
            </thead>
            <tbody>
              {visibles.map((p) => {
                const elegida = seleccionado === p.alimento;
                return (
                  <tr
                    key={p.alimento}
                    data-seleccionado={elegida}
                    onClick={() => onSeleccionar(p.alimento)}
                  >
                    <td>
                      <button
                        type="button"
                        className="alimento-boton"
                        aria-pressed={elegida}
                        onClick={(evento) => {
                          evento.stopPropagation();
                          onSeleccionar(p.alimento);
                        }}
                      >
                        {p.alimento}
                      </button>
                    </td>
                    <td className="celda-numerica">
                      {formatearSoles(p.precio_min)}
                    </td>
                    <td className="celda-numerica">
                      {formatearSoles(p.precio_max)}
                    </td>
                    <td className="celda-numerica">
                      {formatearSoles(p.precio_mediana)}
                    </td>
                    <td className="celda-numerica">
                      {p.unidad === "L" ? "L" : "kg"}
                    </td>
                    <td className={`celda-numerica ${claseCambio(p.cambio_7d)}`}>
                      {formatearCambio(p.cambio_7d)}
                      {p.alerta_salto && (
                        <span className="chip" role="status">
                          {" "}Alerta de salto
                        </span>
                      )}
                    </td>
                    <td>{p.fecha || "—"}</td>
                    <td>{p.fuente || "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {ordenados.length > 0 && (
        <div className="tabla-pie">
          <p className="paginacion-info">
            10 productos por pagina
          </p>
          <nav className="paginacion" aria-label="Paginar alimentos">
            <button
              type="button"
              className="boton boton-secundario"
              onClick={() => setPagina(Math.max(0, paginaEfectiva - 1))}
              disabled={paginaEfectiva === 0}
              aria-label="Ver los 10 alimentos anteriores"
            >
              {"\u2190"} 10 anteriores
            </button>
            <span className="paginacion-info">
              {paginaEfectiva + 1} / {totalPaginas}
            </span>
            <button
              type="button"
              className="boton boton-secundario"
              onClick={() => setPagina(
                Math.min(totalPaginas - 1, paginaEfectiva + 1))}
              disabled={paginaEfectiva >= totalPaginas - 1}
              aria-label="Ver los 10 alimentos siguientes"
            >
              10 siguientes {"\u2192"}
            </button>
          </nav>
        </div>
      )}
    </section>
  );
}
