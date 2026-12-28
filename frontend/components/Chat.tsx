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
  embarazo?: boolean;
  lactancia?: boolean;
  condiciones_medicas?: string[];
};

export type MetaTrigger = {
  nutriente: string;
  operador: ">=" | "<=";
  valor: number;
  base: "absoluto" | "g_por_kg_peso";
};

export type Trigger = {
  persona: PersonaTrigger;
  objetivo: { tipo: string };
  metas?: MetaTrigger[];
  presupuesto_semanal?: number | null;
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
  presupuesto?: number | null;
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
  error: string | null;
  onEnviar: (texto: string) => Promise<boolean>;
  nombre: string;
  apellido: string;
  alphaCode: string;
  onNombre: (valor: string) => void;
  onApellido: (valor: string) => void;
  onAlphaCode: (valor: string) => void;
};

export default function Chat({
  mensajes,
  turnos,
  enviando,
  error,
  onEnviar,
  nombre,
  apellido,
  alphaCode,
  onNombre,
  onApellido,
  onAlphaCode,
}: Props) {
  const idBase = useId();
  const entradaId = `${idBase}-entrada`;
  const ayudaId = `${idBase}-ayuda`;
  const [texto, setTexto] = useState("");
  const [errorLocal, setErrorLocal] = useState<string | null>(null);
  const [procesando, setProcesando] = useState(false);
  const listaMensajesRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const lista = listaMensajesRef.current;
    if (lista) {
      lista.scrollTop = lista.scrollHeight;
    }
  }, [mensajes, enviando]);
  const ocupado = enviando || procesando;
  const limiteAlcanzado =
    turnos >= MAX_TURNOS_CHAT || mensajes.length >= MAX_MENSAJES_ESTADO;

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
      <div className="seccion-encabezado">
        <h2>Conversacion</h2>
        <p className="texto-s texto-suave">
          Cuenta tus datos, objetivo y presupuesto. El asistente prepara la
          confirmacion y el optimizador calcula la canasta.
        </p>
      </div>

      <p className="chat-privacidad">
        Tu nombre y apellido se usan solo durante esta conversacion y no se
        guardan.
      </p>
      <div className="chat-datos">
        <div className="campo">
          <label htmlFor={`${idBase}-nombre`}>Nombre</label>
          <input
            id={`${idBase}-nombre`}
            type="text"
            value={nombre}
            onChange={(evento) => onNombre(evento.target.value)}
            maxLength={60}
            autoComplete="off"
            placeholder="Tu nombre"
            disabled={ocupado}
          />
        </div>
        <div className="campo">
          <label htmlFor={`${idBase}-apellido`}>Apellido</label>
          <input
            id={`${idBase}-apellido`}
            type="text"
            value={apellido}
            onChange={(evento) => onApellido(evento.target.value)}
            maxLength={60}
            autoComplete="off"
            placeholder="Tu apellido"
            disabled={ocupado}
          />
        </div>
        <div className="campo">
          <label htmlFor={`${idBase}-alpha`}>Codigo de prueba alpha</label>
          <input
            id={`${idBase}-alpha`}
            type="text"
            value={alphaCode}
            onChange={(evento) => onAlphaCode(evento.target.value)}
            maxLength={80}
            autoComplete="off"
            placeholder="ALPHA-XXXX-XXXX"
            disabled={ocupado}
          />
        </div>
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
            Escribe, por ejemplo: tengo 30 anos, mido 170 cm, peso 70 kg,
            trabajo sedentario, quiero ahorrar y mi presupuesto es 150 soles.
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
      </div>

      {mensajeError && (
        <div className="aviso aviso-error" role="alert">
          <p>{mensajeError}</p>
        </div>
      )}

      <form className="chat-form" onSubmit={manejarEnvio} noValidate>
        <div className="campo">
          <label htmlFor={entradaId}>Mensaje</label>
          <input
            id={entradaId}
            type="text"
            value={texto}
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
                : "Escribe tu respuesta"
            }
            autoComplete="off"
            disabled={ocupado || limiteAlcanzado}
            aria-describedby={ayudaId}
            aria-invalid={mensajeError ? true : undefined}
          />
        </div>
        <button
          type="submit"
          className="boton boton-primario"
          disabled={ocupado || limiteAlcanzado}
        >
          {ocupado ? "Enviando..." : "Enviar"}
        </button>
      </form>

      <div className="chat-pie">
        <p id={ayudaId}>
          Turnos usados: {Math.min(turnos, MAX_TURNOS_CHAT)} de{" "}
          {MAX_TURNOS_CHAT}. Los mensajes no se guardan en el navegador.
        </p>
        {ocupado && (
          <p role="status" aria-live="polite">
            El asistente esta respondiendo...
          </p>
        )}
      </div>
    </section>
  );
}
