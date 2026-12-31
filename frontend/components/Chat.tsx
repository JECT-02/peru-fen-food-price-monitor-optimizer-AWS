"use client";

import { useEffect, useId, useRef, useState } from "react";

export type MensajeChat = {
  role: "user" | "assistant";
  content: string;
};

export type PersonaTrigger = {
  edad: number;
  sexo: "varon" | "mujer";
  peso_kg: number;
  estatura_cm: number;
  actividad: "sedentario" | "ligero" | "moderado" | "alto";
};

export type MetaTrigger = {
  nutriente: string;
  operador: ">=" | "<=";
  valor: number;
  base: "absoluto" | "g_por_kg_peso";
};

export type Trigger = {
  persona: PersonaTrigger;
  objetivo: { tipo: string; tipos?: string[] };
  metas?: MetaTrigger[];
  alergias?: string[];
  exclusiones?: string[];
  dias?: number;
};

export type MetaNormalizada = {
  nutriente: string;
  operador: string;
  valor_dia: number;
};

export type Revision = {
  estado: string;
  motivo?: string;
  clamps?: string[];
  requerimientos?: Record<string, number>;
  metas?: Record<string, MetaNormalizada>;
  persona?: PersonaTrigger;
  objetivo?: string;
  objetivos?: string[];
  alergias?: string[];
  exclusiones?: string[];
  dias?: number;
};

export const MAX_MENSAJES_ESTADO = 10;
export const MAX_TURNOS_CHAT = Math.floor(MAX_MENSAJES_ESTADO / 2);

type Props = {
  mensajes: MensajeChat[];
  turnos: number;
  enviando: boolean;
  actualizando?: boolean;
  error: string | null;
  onEnviar: (texto: string) => Promise<boolean>;
  sinLimiteTurnos: boolean;
};

export default function Chat({
  mensajes,
  turnos,
  enviando,
  actualizando = false,
  error,
  onEnviar,
  sinLimiteTurnos,
}: Props) {
  const idBase = useId();
  const entradaId = `${idBase}-entrada`;
  const ayudaId = `${idBase}-ayuda`;
  const [texto, setTexto] = useState("");
  const [errorLocal, setErrorLocal] = useState<string | null>(null);
  const [procesando, setProcesando] = useState(false);
  const listaMensajesRef = useRef<HTMLDivElement | null>(null);
  const entradaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    const lista = listaMensajesRef.current;
    if (lista) {
      lista.scrollTop = lista.scrollHeight;
    }
  }, [mensajes, enviando]);

  useEffect(() => {
    const entrada = entradaRef.current;
    if (!entrada) {
      return;
    }
    entrada.style.height = "auto";
    entrada.style.height = `${Math.min(entrada.scrollHeight, 220)}px`;
  }, [texto]);
  const ocupado = enviando || procesando || actualizando;
  const pensando = enviando || (procesando && !actualizando);
  const limiteAlcanzado = !sinLimiteTurnos && (
    turnos >= MAX_TURNOS_CHAT || mensajes.length >= MAX_MENSAJES_ESTADO);

  async function manejarEnvio(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (ocupado || limiteAlcanzado) {
      return;
    }
    const limpio = texto.trim();
    if (!limpio) {
      setErrorLocal("Escribe un mensaje para continuar.");
      return;
    }
    if (limpio.length > 1000) {
      setErrorLocal("El mensaje supera los 1000 caracteres.");
      return;
    }
    setErrorLocal(null);
    setProcesando(true);
    try {
      const entregado = await onEnviar(limpio);
      if (entregado) {
        setTexto("");
      }
    } finally {
      setProcesando(false);
    }
  }

  const mensajeError = errorLocal ?? error;

  return (
    <section className="tarjeta chat" aria-label="Conversacion con el asistente">
      <div className="chat-cabecera">
        <div className="chat-identidad">
          <span className="chat-marca" aria-hidden="true">A</span>
          <div className="seccion-encabezado">
            <h2>Asistente</h2>
            <p className="texto-xs texto-suave">
              Ajusta tu plan con tus palabras; el optimizador calcula.
            </p>
          </div>
        </div>
        <p className="chat-privacidad">
          La conversacion vive solo en esta sesion y no se guarda.
        </p>
      </div>

      <div
        ref={listaMensajesRef}
        className="chat-mensajes"
        role="log"
        aria-live="polite"
        aria-label="Mensajes de la conversacion"
      >
        {mensajes.length === 0 && (
          <p className="chat-vacio">
            El asistente ya recibe los datos del formulario. Escribe solo si
            quieres ajustar algo, por ejemplo: quiero mas proteina y menos
            calorias, o excluye el cerdo.
          </p>
        )}
        {mensajes.map((mensaje, indice) => (
          <div
            key={`${mensaje.role}-${indice}`}
            className={`burbuja ${mensaje.role === "user" ? "burbuja-usuario" : "burbuja-asistente"}`}
          >
            <span className="sr-only">
              {mensaje.role === "user" ? "Tu:" : "Asistente:"}
            </span>
            {mensaje.content}
          </div>
        ))}
        {pensando && (
          <div
            className="burbuja burbuja-asistente burbuja-pensando"
            role="status"
            aria-live="polite"
          >
            <span className="sr-only">El asistente esta pensando...</span>
            <span className="puntos-pensando" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
          </div>
        )}
      </div>

      {mensajeError && (
        <div className="aviso aviso-error" role="alert">
          <p>{mensajeError}</p>
        </div>
      )}

      <form className="chat-form" onSubmit={manejarEnvio} noValidate>
        <div className="chat-compositor">
          <label className="sr-only" htmlFor={entradaId}>Mensaje</label>
          <textarea
            ref={entradaRef}
            id={entradaId}
            value={texto}
            rows={1}
            onChange={(evento) => {
              setTexto(evento.target.value);
              if (errorLocal) {
                setErrorLocal(null);
              }
            }}
            maxLength={1000}
            placeholder={
              limiteAlcanzado
                ? "Limite de turnos alcanzado"
                : "Escribe un mensaje..."
            }
            autoComplete="off"
            disabled={ocupado || limiteAlcanzado}
            aria-describedby={ayudaId}
            aria-invalid={mensajeError ? true : undefined}
          />
          <button
            type="submit"
            className="chat-enviar"
            aria-label="Enviar mensaje"
            disabled={ocupado || limiteAlcanzado}
          >
            {pensando ? "..." : "Enviar"}
          </button>
        </div>
      </form>

      <div className="chat-pie">
        <p id={ayudaId}>
          {sinLimiteTurnos
            ? "Sesion de cuenta: sin limite de turnos. Los mensajes no se guardan en el navegador."
            : `Turnos usados: ${Math.min(turnos, MAX_TURNOS_CHAT)} de ${MAX_TURNOS_CHAT}. Los mensajes no se guardan en el navegador.`}
        </p>
        {actualizando && (
          <p role="status" aria-live="polite">
            Actualizando tu plan...
          </p>
        )}
      </div>
    </section>
  );
}
