"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import AvisoDatos from "../../components/AvisoDatos";
import GraficoEvolucion, {
  type DatosHistoria,
} from "../../components/GraficoEvolucion";
import TablaPrecios, {
  type DatosPrecios,
  type Precio,
} from "../../components/TablaPrecios";

const API = process.env.NEXT_PUBLIC_API_URL ?? "";

type Granularidad = "dia" | "mes" | "anio";

const GRANULARIDADES: {
  id: Granularidad;
  etiqueta: string;
  dias: number;
  ayuda: string;
}[] = [
  { id: "dia", etiqueta: "Dia", dias: 7, ayuda: "Ultimos 7 dias" },
  { id: "mes", etiqueta: "Mes", dias: 30, ayuda: "Ultimos 30 dias" },
  { id: "anio", etiqueta: "Anio", dias: 365, ayuda: "Ultimos 365 dias" },
];

function diasDe(granularidad: Granularidad): number {
  return (
    GRANULARIDADES.find((item) => item.id === granularidad)?.dias ?? 7
  );
}

function alimentoMasVariable(precios: Precio[]): string | null {
  if (precios.length === 0) {
    return null;
  }
  let elegido: Precio | null = null;
  let magnitud = -1;
  for (const precio of precios) {
    const valor = Math.abs(precio.cambio_7d ?? 0);
    const tieneCambio = precio.cambio_7d !== null && precio.cambio_7d !== undefined;
    if (
      elegido === null ||
      (tieneCambio && (elegido.cambio_7d === null || valor > magnitud))
    ) {
      elegido = precio;
      magnitud = tieneCambio ? valor : -1;
    }
  }
  return elegido?.alimento ?? null;
}

export default function Dashboard() {
  const [datos, setDatos] = useState<DatosPrecios | null>(null);
  const [cargandoPrecios, setCargandoPrecios] = useState(true);
  const [errorPrecios, setErrorPrecios] = useState<string | null>(null);
  const [seleccionado, setSeleccionado] = useState<string | null>(null);
  const [granularidad, setGranularidad] = useState<Granularidad>("dia");
  const [historia, setHistoria] = useState<DatosHistoria | null>(null);
  const [cargandoHistoria, setCargandoHistoria] = useState(false);
  const [errorHistoria, setErrorHistoria] = useState<string | null>(null);
  const [reintentoHistoria, setReintentoHistoria] = useState(0);

  const cargarPrecios = useCallback(async () => {
    setCargandoPrecios(true);
    setErrorPrecios(null);
    try {
      const respuesta = await fetch(`${API}/precios`);
      if (!respuesta.ok) {
        throw new Error("respuesta no valida");
      }
      const cuerpo = (await respuesta.json()) as DatosPrecios;
      const precios = Array.isArray(cuerpo.precios) ? cuerpo.precios : [];
      setDatos({ ...cuerpo, precios });
      setSeleccionado((previo) => {
        if (previo && precios.some((p) => p.alimento === previo)) {
          return previo;
        }
        return alimentoMasVariable(precios);
      });
    } catch {
      setErrorPrecios(
        "No fue posible cargar los precios. Revisa tu conexion e intenta de nuevo."
      );
      setDatos(null);
    } finally {
      setCargandoPrecios(false);
    }
  }, []);

  useEffect(() => {
    void cargarPrecios();
  }, [cargarPrecios]);

  const dias = diasDe(granularidad);

  useEffect(() => {
    if (!seleccionado) {
      setHistoria(null);
      setErrorHistoria(null);
      setCargandoHistoria(false);
      return;
    }
    let activo = true;
    setCargandoHistoria(true);
    setErrorHistoria(null);
    setHistoria(null);
    const parametros = new URLSearchParams({
      alimento: seleccionado,
      dias: String(dias),
    });
    fetch(`${API}/historia?${parametros.toString()}`)
      .then(async (respuesta) => {
        if (!respuesta.ok) {
          throw new Error("respuesta no valida");
        }
        return (await respuesta.json()) as DatosHistoria;
      })
      .then((cuerpo) => {
        if (activo) {
          setHistoria(cuerpo);
        }
      })
      .catch(() => {
        if (activo) {
          setErrorHistoria(
            "No fue posible cargar la historia del precio para este alimento."
          );
        }
      })
      .finally(() => {
        if (activo) {
          setCargandoHistoria(false);
        }
      });
    return () => {
      activo = false;
    };
  }, [seleccionado, dias, reintentoHistoria]);

  const precios = datos?.precios ?? [];
  const sinDatos = !cargandoPrecios && !errorPrecios && precios.length === 0;
  const seleccionActual = precios.find(
    (precio) => precio.alimento === seleccionado
  );
  const sustitutosBaratos =
    seleccionActual?.grupo && seleccionActual.precio_min !== null
      ? precios
          .filter(
            (precio) =>
              precio.alimento !== seleccionActual.alimento &&
              precio.grupo === seleccionActual.grupo &&
              (precio.unidad ?? "kg") ===
                (seleccionActual.unidad ?? "kg") &&
              precio.precio_min !== null &&
              precio.precio_min < (seleccionActual.precio_min as number)
          )
          .sort(
            (a, b) => (a.precio_min ?? 0) - (b.precio_min ?? 0)
          )
          .slice(0, 3)
      : [];

  return (
    <main id="contenido" className="contenedor pagina">
      <div className="cabecera-pagina">
        <div className="cabecera-pagina-texto">
          <p className="sobrelinea">Precios diarios en Lima</p>
          <h1>Evolucion de precios de la canasta</h1>
          <p className="texto-suave">
            Tabla de precios mayoristas y minoristas por alimento. Ordena por
            variacion semanal y selecciona una fila para ver su serie diaria.
          </p>
        </div>
        <Link className="boton boton-primario" href="/planificador">
          Armar mi plan
        </Link>
      </div>

      <div className="barra-dashboard">
        <AvisoDatos
          edadDias={datos?.edad_datos_dias}
          frescura={datos?.frescura_por_fuente}
        />
        <div
          className="selector-granularidad"
          role="group"
          aria-label="Granularidad del grafico de evolucion"
        >
          {GRANULARIDADES.map((opcion) => (
            <button
              key={opcion.id}
              type="button"
              aria-pressed={granularidad === opcion.id}
              title={opcion.ayuda}
              onClick={() => setGranularidad(opcion.id)}
            >
              {opcion.etiqueta}
            </button>
          ))}
        </div>
      </div>

      {cargandoPrecios && (
        <div
          className="rejilla-dashboard"
          aria-busy="true"
          role="status"
          aria-live="polite"
        >
          <p className="sr-only">Cargando precios de la canasta...</p>
          <div className="tarjeta esqueleto" aria-hidden="true">
            <div className="esqueleto-linea esqueleto-linea-corta" />
            <div className="esqueleto-bloque" />
            <div className="esqueleto-bloque" />
            <div className="esqueleto-bloque" />
            <div className="esqueleto-bloque" />
          </div>
          <div className="tarjeta esqueleto" aria-hidden="true">
            <div className="esqueleto-linea esqueleto-linea-media" />
            <div className="esqueleto-bloque esqueleto-alto" />
          </div>
        </div>
      )}

      {!cargandoPrecios && errorPrecios && (
        <div className="aviso aviso-error" role="alert">
          <p>{errorPrecios}</p>
          <div>
            <button
              type="button"
              className="boton boton-secundario"
              onClick={() => void cargarPrecios()}
            >
              Reintentar
            </button>
          </div>
        </div>
      )}

      {sinDatos && (
        <div className="estado-vacio" role="status">
          <h2>Sin datos de precios todavia</h2>
          <p>
            La ingesta se ejecuta todos los dias a las 05:00 y 21:00 (hora de
            Lima). El dashboard se llena con la primera corrida completa.
          </p>
        </div>
      )}

      {!cargandoPrecios && !errorPrecios && precios.length > 0 && (
        <div className="rejilla-dashboard">
          <TablaPrecios
            precios={precios}
            seleccionado={seleccionado}
            onSeleccionar={setSeleccionado}
          />
          <GraficoEvolucion
            alimento={seleccionado}
            dias={dias}
            datos={historia}
            cargando={cargandoHistoria}
            error={errorHistoria}
            onReintentar={() => setReintentoHistoria((valor) => valor + 1)}
          />
        </div>
      )}

      {!cargandoPrecios && seleccionActual && sustitutosBaratos.length > 0 && (
        <section className="tarjeta" aria-label="Sustitutos baratos">
          <h2>Sustitutos mas baratos de {seleccionActual.alimento}</h2>
          <p className="texto-s texto-suave">
            Alimentos del mismo grupo con precio minimo menor.
          </p>
          <ul className="lista-simple">
            {sustitutosBaratos.map((sustituto) => (
              <li key={sustituto.alimento}>
                <button
                  type="button"
                  className="alimento-boton"
                  onClick={() => setSeleccionado(sustituto.alimento)}
                >
                  {sustituto.alimento}
                </button>{" "}
                S/ {sustituto.precio_min?.toFixed(2)}
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}
