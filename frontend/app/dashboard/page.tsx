"use client";

import { useEffect, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "";

type Precio = {
  alimento: string;
  grupo: string | null;
  precio_min: number | null;
  precio_max: number | null;
  precio_mediana: number | null;
  cambio_7d: number | null;
  fecha: string;
  fuente: string;
};

type DatosPrecios = {
  version_datos: string | null;
  edad_datos_dias: number | null;
  precios: Precio[];
};

export default function Dashboard() {
  const [datos, setDatos] = useState<DatosPrecios | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let activo = true;
    async function cargar() {
      try {
        const respuesta = await fetch(`${API}/precios`);
        if (!activo) return;
        setDatos(await respuesta.json());
      } catch {
        if (activo) setError("No fue posible cargar los precios.");
      }
    }
    cargar();
    return () => {
      activo = false;
    };
  }, []);

  const precios = datos?.precios ?? [];
  const masCaros = [...precios]
    .sort((a, b) => (b.precio_min ?? 0) - (a.precio_min ?? 0))
    .slice(0, 10);
  const sustitutos = sustitutosPorGrupo(precios);
  const alzas = [...precios]
    .filter((p) => p.cambio_7d !== null && p.cambio_7d !== undefined)
    .sort((a, b) => (b.cambio_7d ?? 0) - (a.cambio_7d ?? 0))
    .slice(0, 5);

  return (
    <main>
      <h1>Precios de la canasta (Lima)</h1>
      <p>
        <a href="/">Ir al planificador</a>
      </p>
      <p>
        {datos === null && !error && "Cargando precios..."}
        {error}
        {datos && datos.version_datos
          ? `Precios del ${datos.version_datos} (hace ${datos.edad_datos_dias} dias).`
          : datos && "Sin datos de precios todavia."}
      </p>

      <section>
        <h2>Mayores alzas de la semana</h2>
        {alzas.length === 0 && (
          <p>Sin datos de cambio semanal todavia.</p>
        )}
        {alzas.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Alimento</th>
                <th>Cambio 7 dias</th>
                <th>Precio minimo</th>
              </tr>
            </thead>
            <tbody>
              {alzas.map((p) => (
                <tr key={p.alimento}>
                  <td>{p.alimento}</td>
                  <td>{((p.cambio_7d ?? 0) * 100).toFixed(1)}%</td>
                  <td>S/ {p.precio_min}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section>
        <h2>Alimentos mas caros (por kg)</h2>
        <table>
          <thead>
            <tr>
              <th>Alimento</th>
              <th>Grupo</th>
              <th>Minimo</th>
              <th>Mediana</th>
              <th>Maximo</th>
            </tr>
          </thead>
          <tbody>
            {masCaros.map((p) => (
              <tr key={p.alimento}>
                <td>{p.alimento}</td>
                <td>{p.grupo ?? "-"}</td>
                <td>S/ {p.precio_min ?? "-"}</td>
                <td>S/ {p.precio_mediana ?? "-"}</td>
                <td>S/ {p.precio_max ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h2>Sustitutos baratos por grupo (por kg)</h2>
        <table>
          <thead>
            <tr>
              <th>Grupo</th>
              <th>Alimento mas barato</th>
              <th>Precio minimo</th>
            </tr>
          </thead>
          <tbody>
            {sustitutos.map((p) => (
              <tr key={p.grupo}>
                <td>{p.grupo}</td>
                <td>{p.alimento}</td>
                <td>S/ {p.precio_min}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}

function sustitutosPorGrupo(precios: Precio[]) {
  const grupos = new Map<string, Precio>();
  for (const p of precios) {
    if (!p.grupo || p.precio_min === null) {
      continue;
    }
    const actual = grupos.get(p.grupo);
    if (!actual || (actual.precio_min ?? 0) > p.precio_min) {
      grupos.set(p.grupo, p);
    }
  }
  return [...grupos.values()].sort((a, b) =>
    a.grupo!.localeCompare(b.grupo!));
}
