"use client";

import { useId, useState } from "react";

import type { SesionCuenta } from "../lib/cognito";

export type PlanHistorial = {
  plan_id: string;
  creado_en: string;
  estado: string;
  objetivo?: string | null;
  objetivos?: string[];
  dias?: number | null;
  costo_total?: number | null;
  alimentos?: { nombre: string; gramos?: number | null }[];
  disponible?: boolean;
};

const OBJETIVOS_ETIQUETA: Record<string, string> = {
  min_costo: "Ahorrar",
  max_proteina: "Mas proteina",
  max_hierro: "Mas hierro",
  max_calcio: "Mas calcio",
  max_vitamina_a: "Mas vitamina A",
  max_vitamina_c: "Mas vitamina C",
  min_calorias: "Menos calorias",
  min_carbohidrato: "Menos carbohidratos",
  min_grasa: "Menos grasa",
};

type Props = {
  sesion: SesionCuenta | null;
  nombreVisible: string;
  onNombreVisible: (valor: string) => void;
  onIniciar: (email: string, password: string) => Promise<string | null>;
  onCerrar: () => void;
  historial: PlanHistorial[];
  cargandoHistorial: boolean;
  onAbrirPlan?: (planId: string) => void;
  abriendoPlanId?: string | null;
  avisoCuenta?: string | null;
};

function etiquetasObjetivos(plan: PlanHistorial): string {
  const lista = plan.objetivos && plan.objetivos.length > 0
    ? plan.objetivos
    : plan.objetivo
      ? [plan.objetivo]
      : [];
  return lista
    .map((item) => OBJETIVOS_ETIQUETA[item] ?? item)
    .join(" + ");
}

function fechaLegible(valor: string): string {
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) {
    return valor;
  }
  return fecha.toLocaleString("es-PE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function CuentaBarra({
  sesion,
  nombreVisible,
  onNombreVisible,
  onIniciar,
  onCerrar,
  historial,
  cargandoHistorial,
  onAbrirPlan,
  abriendoPlanId = null,
  avisoCuenta = null,
}: Props) {
  const idBase = useId();
  const [mostrarAcceso, setMostrarAcceso] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function enviarAcceso(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (enviando) {
      return;
    }
    if (!email.trim() || !password) {
      setError("Ingresa tu correo y contrasena.");
      return;
    }
    setEnviando(true);
    setError(null);
    const fallo = await onIniciar(email.trim(), password);
    setEnviando(false);
    if (fallo) {
      setError(fallo);
      return;
    }
    setPassword("");
    setMostrarAcceso(false);
  }

  if (sesion) {
    return (
      <section className="tarjeta cuenta-barra" aria-label="Cuenta">
        <div className="cuenta-cabecera">
          <div>
            <p className="sobrelinea">Cuenta</p>
            <p className="texto-s">
              Sesion iniciada: <strong>{sesion.email || "cuenta"}</strong>
            </p>
            <p className="texto-xs texto-suave">
              Tu perfil y tu historial de planes se guardan en tu cuenta. La
              conversacion no se guarda.
            </p>
          </div>
          <button
            type="button"
            className="boton boton-secundario"
            onClick={onCerrar}
          >
            Cerrar sesion
          </button>
        </div>
        <div className="campo cuenta-nombre">
          <label htmlFor={`${idBase}-nombre`}>
            Nombre visible (opcional, solo para el saludo)
          </label>
          <input
            id={`${idBase}-nombre`}
            type="text"
            value={nombreVisible}
            onChange={(evento) => onNombreVisible(evento.target.value)}
            maxLength={60}
            autoComplete="off"
            placeholder="Como quieres que te salude"
          />
        </div>
        {avisoCuenta && (
          <div className="aviso aviso-advertencia" role="status">
            <p>{avisoCuenta}</p>
          </div>
        )}
        <div className="cuenta-historial">
          <h2>Historial de planes</h2>
          {cargandoHistorial && (
            <p className="texto-s texto-suave">Cargando historial...</p>
          )}
          {!cargandoHistorial && historial.length === 0 && (
            <p className="texto-s texto-suave">
              Todavia no tienes planes guardados. Al optimizar se guardara un
              resumen en tu cuenta.
            </p>
          )}
          {!cargandoHistorial && historial.length > 0 && (
            <ul className="historial-lista">
              {historial.map((plan) => (
                <li key={plan.plan_id}>
                  <span className="texto-s">
                    {fechaLegible(plan.creado_en)}
                  </span>
                  <span className="texto-s">
                    {etiquetasObjetivos(plan) || plan.estado}
                    {typeof plan.dias === "number"
                      ? ` · ${plan.dias} dias`
                      : ""}
                  </span>
                  <span className="texto-s texto-suave">
                    {typeof plan.costo_total === "number"
                      ? `S/ ${plan.costo_total.toFixed(2)}`
                      : plan.estado}
                  </span>
                  {onAbrirPlan && (
                    <button
                      type="button"
                      className="boton boton-secundario historial-abrir"
                      onClick={() => onAbrirPlan(plan.plan_id)}
                      disabled={plan.disponible === false}
                      title={plan.disponible === false
                        ? "Plan antiguo: solo se guardo el resumen"
                        : "Abrir este plan"}
                    >
                      {abriendoPlanId === plan.plan_id
                        ? "Abriendo..."
                        : plan.disponible === false
                          ? "Solo resumen"
                          : "Ver plan"}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    );
  }

  return (
    <section className="tarjeta cuenta-barra" aria-label="Cuenta">
      <div className="cuenta-cabecera">
        <div>
          <p className="sobrelinea">Modo invitado</p>
          <p className="texto-s">
            Puedes usar el planificador sin crear cuenta ni ingresar tu nombre.
            Como invitado tienes un limite de 5 mensajes por dispositivo y tus
            datos no se guardan.
          </p>
          <p className="texto-xs texto-suave">
            Si tienes una cuenta creada por el administrador, inicia sesion
            para guardar tu perfil y tu historial de planes.
          </p>
        </div>
        {!mostrarAcceso && (
          <button
            type="button"
            className="boton boton-secundario"
            onClick={() => setMostrarAcceso(true)}
          >
            Iniciar sesion
          </button>
        )}
      </div>
      {mostrarAcceso && (
        <form
          className="formulario-rejilla"
          onSubmit={enviarAcceso}
          noValidate
          aria-label="Inicio de sesion"
        >
          <div className="campo">
            <label htmlFor={`${idBase}-email`}>Correo</label>
            <input
              id={`${idBase}-email`}
              type="email"
              value={email}
              onChange={(evento) => {
                setEmail(evento.target.value);
                if (error) setError(null);
              }}
              autoComplete="username"
              placeholder="tu-correo@ejemplo.com"
              disabled={enviando}
              maxLength={254}
            />
          </div>
          <div className="campo">
            <label htmlFor={`${idBase}-password`}>Contrasena</label>
            <input
              id={`${idBase}-password`}
              type="password"
              value={password}
              onChange={(evento) => {
                setPassword(evento.target.value);
                if (error) setError(null);
              }}
              autoComplete="current-password"
              disabled={enviando}
              maxLength={128}
            />
          </div>
          {error && (
            <div className="campo-ancho">
              <div className="aviso aviso-error" role="alert">
                <p>{error}</p>
              </div>
            </div>
          )}
          <div className="acciones campo-ancho">
            <button
              type="submit"
              className="boton boton-primario"
              disabled={enviando}
            >
              {enviando ? "Ingresando..." : "Entrar"}
            </button>
            <button
              type="button"
              className="boton boton-secundario"
              onClick={() => {
                setMostrarAcceso(false);
                setError(null);
                setPassword("");
              }}
              disabled={enviando}
            >
              Cancelar
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
