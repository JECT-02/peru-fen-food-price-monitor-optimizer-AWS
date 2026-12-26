"use client";

import { useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "";

type MensajeChat = { role: "user" | "assistant"; content: string };

type Trigger = {
  persona: {
    edad: number;
    sexo: "varon" | "mujer";
    peso_kg: number;
    estatura_cm: number;
    actividad: "sedentario" | "ligero" | "moderado" | "alto";
  };
  objetivo: { tipo: string };
  metas?: {
    nutriente: string;
    operador: string;
    valor: number;
    base: string;
  }[];
  presupuesto_semanal?: number;
  alergias?: string[];
  exclusiones?: string[];
  dias?: number;
};

type Revision = {
  estado: string;
  motivo?: string;
  clamps?: string[];
};

type Canasta = {
  estado: string;
  objetivo?: string;
  costo_alimentos?: number;
  costo_total?: number;
  mensaje?: string;
  excluidos?: string[];
  clamps?: string[];
  narrada?: number;
  alternativas?: Alternativa[];
  alimentos?: { nombre: string; gramos: number; costo: number }[];
  nutrientes?: Record<string, number>;
  menu?: unknown;
};

type Alternativa = {
  estado: string;
  costo_alimentos?: number;
  costo_total?: number;
  alimentos?: { nombre: string; gramos: number; costo: number }[];
  nutrientes?: Record<string, number>;
};

const DISCLAIMER =
  "Herramienta de orientacion, no consejo medico. No apta para embarazo, lactancia ni condiciones medicas.";

export default function Planificador() {
  const [mensajes, setMensajes] = useState<MensajeChat[]>([]);
  const [mensaje, setMensaje] = useState("");
  const [trigger, setTrigger] = useState<Trigger | null>(null);
  const [revision, setRevision] = useState<Revision | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [canasta, setCanasta] = useState<Canasta | null>(null);
  const [notaRedaccion, setNotaRedaccion] = useState("");

  async function pedirPlan(indiceAlternativa: number) {
    if (!trigger || enviando) {
      return;
    }
    setEnviando(true);
    try {
      const respuesta = await fetch(`${API}/planes`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          ...trigger,
          narrar_alternativa: indiceAlternativa,
          nota_redaccion: notaRedaccion,
        }),
      });
      setCanasta(await respuesta.json());
    } finally {
      setEnviando(false);
    }
  }

  async function enviarMensaje(texto: string) {
    if (!texto.trim() || enviando) {
      return;
    }
    setEnviando(true);
    try {
      const respuesta = await fetch(`${API}/conversacion`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          mensaje: texto,
          estado: { mensajes },
        }),
      });
      const datos = await respuesta.json();
      if (respuesta.status === 429) {
        setMensajes((prev) => [
          ...prev,
          { role: "user", content: texto },
          { role: "assistant", content: datos.error ?? "Limite alcanzado." },
        ]);
        return;
      }
      setMensajes((prev) => [
        ...prev,
        { role: "user", content: texto },
        { role: "assistant", content: datos.respuesta ?? "" },
      ]);
      if (datos.trigger) {
        setTrigger(datos.trigger);
      }
      setRevision(datos.revision ?? null);
    } finally {
      setMensaje("");
      setEnviando(false);
    }
  }

  async function confirmarPlan() {
    await pedirPlan(0);
  }

  async function planDirecto(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const datos = new FormData(evento.currentTarget);
    const disparador: Trigger = {
      persona: {
        edad: Number(datos.get("edad")),
        sexo: String(datos.get("sexo")) as Trigger["persona"]["sexo"],
        peso_kg: Number(datos.get("peso_kg")),
        estatura_cm: Number(datos.get("estatura_cm")),
        actividad: String(datos.get("actividad")) as
          Trigger["persona"]["actividad"],
      },
      objetivo: { tipo: String(datos.get("objetivo")) },
      presupuesto_semanal: Number(datos.get("presupuesto")),
      alergias: String(datos.get("alergias") ?? "")
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean),
      exclusiones: String(datos.get("exclusiones") ?? "")
        .split(",")
        .map((e) => e.trim())
        .filter(Boolean),
    };
    setTrigger(disparador);
    setRevision({ estado: "valido" });
    setCanasta(null);
    await pedirPlan(0);
  }

  return (
    <main>
      <h1>Planificador de canasta semanal</h1>
      <p>{DISCLAIMER}</p>
      <p>
        <a href="/dashboard">Ver dashboard de precios</a>
      </p>

      <section>
        <h2>Conversacion</h2>
        <div>
          {mensajes.map((m, i) => (
            <p key={i}>
              <strong>{m.role === "user" ? "Tu" : "Asistente"}:</strong>{" "}
              {m.content}
            </p>
          ))}
          {mensajes.length === 0 && <p>Cuentame tu edad, sexo, peso, estatura, nivel de actividad, objetivo y presupuesto semanal.</p>}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            enviarMensaje(mensaje);
          }}
        >
          <input
            value={mensaje}
            onChange={(e) => setMensaje(e.target.value)}
            placeholder="Escribe tu respuesta"
            disabled={enviando}
          />
          <button type="submit" disabled={enviando || !mensaje.trim()}>
            Enviar
          </button>
        </form>
      </section>

      {revision && trigger && revision.estado === "valido" && (
        <section>
          <h2>Confirmar plan</h2>
          <p>Objetivo: {trigger.objetivo.tipo}</p>
          {trigger.metas?.map((m, i) => (
            <p key={i}>
              Meta: {m.nutriente} {m.operador} {m.valor}{" "}
              {m.base === "g_por_kg_peso" ? "g/kg de peso" : "g/dia"}
            </p>
          ))}
          {(revision.clamps ?? []).map((c, i) => (
            <p key={i}>{c}</p>
          ))}
          <label>
            Indicaciones para el menu (opcional)
            <input
              value={notaRedaccion}
              onChange={(e) => setNotaRedaccion(e.target.value)}
              maxLength={500}
              placeholder="Ej: sin picante, mas desayunos"
            />
          </label>
          <button type="button" onClick={confirmarPlan} disabled={enviando}>
            Optimizar con estos datos
          </button>
        </section>
      )}

      {revision && revision.estado !== "valido" && (
        <p>{revision.motivo ?? DISCLAIMER}</p>
      )}

      <section>
        <h2>Formulario directo</h2>
        <form onSubmit={planDirecto}>
          <label>
            Edad
            <input name="edad" type="number" min={1} max={100} required />
          </label>
          <label>
            Sexo
            <select name="sexo">
              <option value="varon">Varon</option>
              <option value="mujer">Mujer</option>
            </select>
          </label>
          <label>
            Peso (kg)
            <input name="peso_kg" type="number" step="0.1" min={5} max={250} required />
          </label>
          <label>
            Estatura (cm)
            <input name="estatura_cm" type="number" min={60} max={230} required />
          </label>
          <label>
            Actividad
            <select name="actividad">
              <option value="sedentario">Sedentario</option>
              <option value="ligero">Ligero</option>
              <option value="moderado">Moderado</option>
              <option value="alto">Alto</option>
            </select>
          </label>
          <label>
            Objetivo
            <select name="objetivo">
              <option value="min_costo">Minimizar costo</option>
              <option value="max_proteina">Maximizar proteina</option>
              <option value="max_hierro">Maximizar hierro</option>
              <option value="max_calcio">Maximizar calcio</option>
              <option value="min_carbohidrato">Menos carbohidratos</option>
            </select>
          </label>
          <label>
            Presupuesto semanal (S/)
            <input name="presupuesto" type="number" min={1} defaultValue={150} required />
          </label>
          <label>
            Alergias (separadas por coma)
            <input name="alergias" type="text" />
          </label>
          <label>
            Exclusiones (separadas por coma)
            <input name="exclusiones" type="text" />
          </label>
          <button type="submit" disabled={enviando}>
            Generar plan
          </button>
        </form>
      </section>

      {canasta && <CanastaVista canasta={canasta} elegir={pedirPlan} />}
    </main>
  );
}

function CanastaVista({ canasta, elegir }: {
  canasta: Canasta;
  elegir: (indice: number) => void;
}) {
  if (canasta.estado === "infactible") {
    return (
      <section>
        <h2>Plan</h2>
        <p>{canasta.mensaje ?? "No fue posible armar la canasta."}</p>
      </section>
    );
  }
  const narrada = canasta.narrada ?? 0;
  return (
    <section>
      <h2>Plan</h2>
      <p>Objetivo: {canasta.objetivo}</p>
      <p>Costo semanal de alimentos: S/ {canasta.costo_alimentos}</p>
      <p>Costo total estimado: S/ {canasta.costo_total}</p>
      {(canasta.clamps ?? []).map((c, i) => (
        <p key={i}>{c}</p>
      ))}
      <h3>Lista de compras</h3>
      <ul>
        {(canasta.alimentos ?? []).map((a) => (
          <li key={a.nombre}>
            {a.nombre}: {a.gramos} g (S/ {a.costo})
          </li>
        ))}
      </ul>
      <h3>Aporte semanal</h3>
      <ul>
        {Object.entries(canasta.nutrientes ?? {}).map(([n, v]) => (
          <li key={n}>
            {n}: {v}
          </li>
        ))}
      </ul>
      {(canasta.alternativas ?? []).length > 0 && (
        <>
          <h3>Otras canastas casi iguales de baratas</h3>
          <ul>
            {(canasta.alternativas ?? []).map((alt, i) => {
              const indiceCompleta = i < narrada ? i : i + 1;
              return (
                <li key={i}>
                  Canasta alternativa {indiceCompleta}: S/{" "}
                  {alt.costo_alimentos} | {(alt.alimentos ?? []).length}{" "}
                  alimentos |{" "}
                  <button type="button" onClick={() => elegir(indiceCompleta)}>
                    Ver menu de esta canasta
                  </button>
                </li>
              );
            })}
          </ul>
        </>
      )}
      {(canasta.excluidos ?? []).length > 0 && (
        <>
          <h3>Excluidos por precio o composicion</h3>
          <p>{(canasta.excluidos ?? []).join(", ")}</p>
        </>
      )}
      <p>{DISCLAIMER}</p>
    </section>
  );
}

