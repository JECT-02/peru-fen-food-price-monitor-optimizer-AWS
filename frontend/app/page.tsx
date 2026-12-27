"use client";

import { useEffect, useState } from "react";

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
  requerimientos?: Record<string, number>;
  metas?: Record<string, { operador: string; valor_dia: number }>;
  vista_previa?: {
    persona: Trigger["persona"];
    objetivo: string;
    metas: Trigger["metas"];
    presupuesto?: number;
  };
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
  edad_datos?: number | null;
  aviso_datos?: string | null;
  rango_costo?: { min: number; max: number };
  conflicto?: {
    metas?: Record<string, unknown>;
    presupuesto?: number | null;
    objetivo?: string;
  };
  alternativas?: Alternativa[];
  alimentos?: {
    nombre: string;
    gramos: number;
    costo: number;
    kcal_aporte?: number;
  }[];
  nutrientes?: Record<string, number>;
  menu?: unknown;
};

type Alternativa = {
  estado: string;
  costo_alimentos?: number;
  costo_total?: number;
  alimentos?: {
    nombre: string;
    gramos: number;
    costo: number;
    kcal_aporte?: number;
  }[];
  nutrientes?: Record<string, number>;
};

const DISCLAIMER =
  "Herramienta de orientacion, no consejo medico. No apta para embarazo, lactancia ni condiciones medicas.";

const OPERADOR_META: Record<string, string> = {
  min_costo: "<=",
  max_proteina: ">=",
  max_hierro: ">=",
  max_calcio: ">=",
  max_vitamina_a: ">=",
  max_vitamina_c: ">=",
  min_carbohidrato: "<=",
  min_grasa: "<=",
};

export default function Planificador() {
  const [mensajes, setMensajes] = useState<MensajeChat[]>([]);
  const [mensaje, setMensaje] = useState("");
  const [trigger, setTrigger] = useState<Trigger | null>(null);
  const [revision, setRevision] = useState<Revision | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [canasta, setCanasta] = useState<Canasta | null>(null);
  const [notaRedaccion, setNotaRedaccion] = useState("");
  const [versionPrecios, setVersionPrecios] = useState<string | null>(null);

  useEffect(() => {
    let activo = true;
    fetch(`${API}/precios`)
      .then((r) => (r.ok ? r.json() : null))
      .then((datos) => {
        if (activo && datos?.version_datos) {
          setVersionPrecios(datos.version_datos);
        }
      })
      .catch(() => undefined);
    return () => {
      activo = false;
    };
  }, []);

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
          ...(versionPrecios ? { version_precios: versionPrecios } : {}),
        }),
      });
      const datos = await respuesta.json();
      if (respuesta.status === 400 || respuesta.status === 429) {
        setCanasta({
          estado: "error",
          mensaje: datos.error ?? datos.motivo ?? "Solicitud rechazada.",
        });
        return;
      }
      setCanasta(datos);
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
      setMensajes((prev) => datos.estado?.mensajes ?? [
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
    const objetivo = String(datos.get("objetivo"));
    const tipoMeta = datos.get("meta_nutriente") as string | null;
    const metaValor = Number(datos.get("meta_valor") ?? 0);
    const metas = tipoMeta && metaValor > 0 ? [{
      nutriente: tipoMeta,
      operador: OPERADOR_META[objetivo] ?? "<=",
      valor: metaValor,
      base: tipoMeta === "proteina" ? "g_por_kg_peso" : "absoluto",
    }] : [];
    const disparador: Trigger = {
      persona: {
        edad: Number(datos.get("edad")),
        sexo: String(datos.get("sexo")) as Trigger["persona"]["sexo"],
        peso_kg: Number(datos.get("peso_kg")),
        estatura_cm: Number(datos.get("estatura_cm")),
        actividad: String(datos.get("actividad")) as
          Trigger["persona"]["actividad"],
      },
      objetivo: { tipo: objetivo },
      metas,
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
    setRevision({
      estado: "valido",
      vista_previa: {
        persona: disparador.persona,
        objetivo,
        metas,
        presupuesto: disparador.presupuesto_semanal,
      },
    });
    setCanasta(null);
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
          {(revision.requerimientos ?? null) && (
            <p>
              Requerimientos diarios derivados: kcal{" "}
              {Math.round(revision.requerimientos!.kcal)}, proteina{" "}
              {Math.round(revision.requerimientos!.proteina)} g
            </p>
          )}
          {trigger.metas?.map((m, i) => (
            <p key={i}>
              Meta: {m.nutriente} {m.operador} {m.valor}{" "}
              {m.base === "g_por_kg_peso" ? "g/kg de peso" : "g/dia"}
            </p>
          ))}
          {revision.metas && Object.entries(revision.metas).length > 0 &&
            Object.entries(revision.metas).map(([n, m], i) => (
              <p key={`r${i}`}>
                Meta derivada: {n} {m.operador} {Math.round(m.valor_dia)} g/dia
              </p>
            ))}
          {revision.vista_previa && (
            <p>
              Datos: {revision.vista_previa.persona.edad} anos,{" "}
              {revision.vista_previa.persona.peso_kg} kg, presupuesto S/{" "}
              {revision.vista_previa.presupuesto}
            </p>
          )}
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
              <option value="max_vitamina_a">Maximizar vitamina A</option>
              <option value="max_vitamina_c">Maximizar vitamina C</option>
              <option value="min_carbohidrato">Menos carbohidratos</option>
              <option value="min_grasa">Menos grasa</option>
            </select>
          </label>
          <label>
            Meta (solo para objetivos max/min)
            <input name="meta_nutriente" type="text" placeholder="ej: proteina" />
          </label>
          <label>
            Valor de la meta
            <input name="meta_valor" type="number" step="0.1" min={0} />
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
            Revisar y confirmar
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
        {canasta.conflicto && (
          <p>
            Metas declaradas:{" "}
            {JSON.stringify(canasta.conflicto.metas ?? {})}
          </p>
        )}
      </section>
    );
  }
  if (canasta.estado === "error") {
    return (
      <section>
        <h2>Plan</h2>
        <p>{canasta.mensaje ?? "Solicitud rechazada."}</p>
      </section>
    );
  }
  const narrada = canasta.narrada ?? 0;
  const rango = canasta.rango_costo;
  return (
    <section>
      <h2>Plan</h2>
      <p>Objetivo: {canasta.objetivo}</p>
      {canasta.aviso_datos && <p>{canasta.aviso_datos}</p>}
      {rango && (
        <p>
          Rango de gasto semanal: S/ {rango.min} - S/ {rango.max}
        </p>
      )}
      <p>Costo semanal de alimentos: S/ {canasta.costo_alimentos}</p>
      <p>Costo total estimado: S/ {canasta.costo_total}</p>
      {(canasta.clamps ?? []).map((c, i) => (
        <p key={i}>{c}</p>
      ))}
      <h3>Lista de compras</h3>
      <ul>
        {(canasta.alimentos ?? []).map((a) => (
          <li key={a.nombre}>
            {a.nombre}: {a.gramos} g (S/ {a.costo}, {a.kcal_aporte ?? 0} kcal)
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
      <MenuVista menu={canasta.menu} />
      <p>{DISCLAIMER}</p>
    </section>
  );
}

type MenuDatos = {
  dias?: {
    comidas?: {
      nombre?: string;
      ingredientes?: Record<string, number>;
    }[];
  }[];
  recetas_sugeridas?: string[];
  nota?: string;
};

function MenuVista({ menu }: { menu: unknown }) {
  if (!menu || typeof menu !== "object") {
    return null;
  }
  const datos = menu as MenuDatos;
  if (!datos.dias || datos.dias.length === 0) {
    if (datos.recetas_sugeridas && datos.recetas_sugeridas.length > 0) {
      return (
        <section>
          <h3>Menu semanal</h3>
          <p>{datos.nota ?? "Recetas sugeridas para esta canasta:"}</p>
          <p>{datos.recetas_sugeridas.join(", ")}</p>
        </section>
      );
    }
    return null;
  }
  return (
    <section>
      <h3>Menu semanal</h3>
      {datos.dias.map((dia, i) => (
        <div key={i}>
          <p>
            <strong>Dia {i + 1}</strong>
          </p>
          <ul>
            {(dia.comidas ?? []).map((comida, j) => (
              <li key={j}>
                {comida.nombre ?? "Comida"}:{" "}
                {Object.entries(comida.ingredientes ?? {})
                  .map(([ing, g]) => `${ing} ${g} g`)
                  .join(", ")}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

