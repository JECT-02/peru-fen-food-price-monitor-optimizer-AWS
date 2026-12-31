"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";

import Alternativas from "../../components/Alternativas";
import AvisoDatos from "../../components/AvisoDatos";
import CanastaVista, { type PlanCanasta } from "../../components/CanastaVista";
import Chat, {
  type MensajeChat,
  type Revision,
  type Trigger,
} from "../../components/Chat";
import Confirmacion from "../../components/Confirmacion";
import CuentaBarra, { type PlanHistorial } from "../../components/CuentaBarra";
import MenuSemanal from "../../components/MenuSemanal";
import MosaicoObjetivos, {
  type PerfilInicial,
} from "../../components/MosaicoObjetivos";
import {
  borrarSesion,
  iniciarSesion,
  leerSesion,
  sesionVigente,
  type SesionCuenta,
} from "../../lib/cognito";

const API = process.env.NEXT_PUBLIC_API_URL ?? "";
const CLAVE_ANONIMA = "canasta_id_anonimo";

const PESTANAS = [
  { id: "canasta", etiqueta: "Canasta" },
  { id: "menu", etiqueta: "Menu" },
  { id: "alternativas", etiqueta: "Alternativas" },
] as const;

type Pestana = (typeof PESTANAS)[number]["id"];

type RespuestaChat = {
  respuesta?: string;
  rechazado?: boolean;
  trigger?: Trigger | null;
  preferencia?: string;
  revision?: Revision | null;
  turnos?: number;
  estado?: { mensajes?: MensajeChat[] };
  error?: string;
};

function combinarNota(nota: string, preferencia: string): string {
  const partes = [nota.trim(), preferencia.trim()]
    .filter(Boolean)
    .filter((valor, indice, lista) =>
      lista.findIndex((otro) => otro.toLowerCase() === valor.toLowerCase())
      === indice
    );
  return partes.join(". ");
}

type ResultadoSolicitud = {
  ok: boolean;
  datos?: PlanCanasta;
  error?: string;
};

const OBJETIVOS_ETIQUETA: Record<string, string> = {
  min_costo: "Ahorrar (minimo costo)",
  max_proteina: "Mas proteina",
  max_hierro: "Mas hierro",
  max_calcio: "Mas calcio",
  max_vitamina_a: "Mas vitamina A",
  max_vitamina_c: "Mas vitamina C",
  min_calorias: "Menos calorias",
  min_carbohidrato: "Menos carbohidratos",
  min_grasa: "Menos grasa",
};

const NUTRIENTES_UNIDAD: Record<string, string> = {
  kcal: "kcal/dia",
  proteina: "g/dia",
  grasa: "g/dia",
  carbohidrato: "g/dia",
  hierro: "mg/dia",
  calcio: "mg/dia",
  vitamina_a: "mcg/dia",
  vitamina_c: "mg/dia",
};

async function leerJson(respuesta: Response): Promise<unknown> {
  try {
    return await respuesta.json();
  } catch {
    return null;
  }
}

function quitarDelimitador(contenido: string): string {
  const coincidencia = contenido.match(
    /^<mensaje_usuario>([\s\S]*)<\/mensaje_usuario>$/
  );
  return coincidencia ? coincidencia[1] : contenido;
}

function contextoDelPlan(plan: PlanCanasta): Record<string, unknown> | null {
  const alimentos = (plan.alimentos ?? []).map((alimento) => ({
    nombre: alimento.nombre,
    gramos: alimento.gramos,
    costo: alimento.costo,
    kcal_aporte: alimento.kcal_aporte,
  }));
  const menu = plan.menu ?? null;
  const completo: Record<string, unknown> = {
    estado: plan.estado,
    objetivo: plan.objetivo,
    base_peso: plan.base_peso ?? "crudo",
    costo_alimentos: plan.costo_alimentos,
    costo_total: plan.costo_total,
    rango_costo: plan.rango_costo,
    nutrientes: plan.nutrientes,
    alimentos,
    menu,
  };
  try {
    if (JSON.stringify(completo).length <= 15000) {
      return completo;
    }
    if (menu && Array.isArray(menu.dias)) {
      const menuReducido = { ...menu, dias: menu.dias.slice(0, 2) };
      const conMenuReducido = { ...completo, menu: menuReducido };
      if (JSON.stringify(conMenuReducido).length <= 15000) {
        return conMenuReducido;
      }
    }
    const sinMenu = {
      estado: plan.estado,
      objetivo: plan.objetivo,
      costo_alimentos: plan.costo_alimentos,
      costo_total: plan.costo_total,
      nutrientes: plan.nutrientes,
      alimentos,
    };
    if (JSON.stringify(sinMenu).length <= 15000) {
      return sinMenu;
    }
    return {
      estado: plan.estado,
      objetivo: plan.objetivo,
      nutrientes: plan.nutrientes,
      alimentos: alimentos.slice(0, 30),
    };
  } catch {
    return null;
  }
}

function esInfactible(plan: PlanCanasta): boolean {
  return !(
    plan.estado.startsWith("optimo") ||
    plan.estado.startsWith("alternativa_")
  );
}

export default function Planificador() {
  const [mensajes, setMensajes] = useState<MensajeChat[]>([]);
  const [mensajesLocales, setMensajesLocales] = useState<MensajeChat[]>([]);
  const [turnos, setTurnos] = useState(0);
  const [enviandoChat, setEnviandoChat] = useState(false);
  const [actualizandoPlanChat, setActualizandoPlanChat] = useState(false);
  const [errorChat, setErrorChat] = useState<string | null>(null);
  const [avisoChat, setAvisoChat] = useState<string | null>(null);
  const [idAnonimo, setIdAnonimo] = useState("");
  const [sesion, setSesion] = useState<SesionCuenta | null>(null);
  const [nombreVisible, setNombreVisible] = useState("");
  const [perfilInicial, setPerfilInicial] = useState<PerfilInicial | null>(null);
  const [perfilVersion, setPerfilVersion] = useState(0);
  const [historial, setHistorial] = useState<PlanHistorial[]>([]);
  const [cargandoHistorial, setCargandoHistorial] = useState(false);
  const [abriendoPlanId, setAbriendoPlanId] = useState<string | null>(null);
  const [avisoCuenta, setAvisoCuenta] = useState<string | null>(null);

  const [revisando, setRevisando] = useState(false);
  const [errorRevision, setErrorRevision] = useState<string | null>(null);
  const [triggerActivo, setTriggerActivo] = useState<Trigger | null>(null);
  const [revision, setRevision] = useState<Revision | null>(null);
  const [nota, setNota] = useState("");
  const [preferenciaChat, setPreferenciaChat] = useState("");
  const [triggerEdicion, setTriggerEdicion] = useState<Trigger | null>(null);
  const [borradorFormulario, setBorradorFormulario] =
    useState<Trigger | null>(null);
  const [edicionId, setEdicionId] = useState(0);

  const [plan, setPlan] = useState<PlanCanasta | null>(null);
  const [triggerPlan, setTriggerPlan] = useState<Trigger | null>(null);
  const [notaPlan, setNotaPlan] = useState("");
  const [notaBasePlan, setNotaBasePlan] = useState("");
  const [enviandoPlan, setEnviandoPlan] = useState(false);
  const [errorPlan, setErrorPlan] = useState<string | null>(null);
  const [errorResultado, setErrorResultado] = useState<string | null>(null);
  const [pestana, setPestana] = useState<Pestana>("canasta");
  const [cargandoAlternativa, setCargandoAlternativa] = useState<number | null>(
    null
  );
  const [reintentandoNarrativa, setReintentandoNarrativa] = useState(false);
  const [desplazarConfirmacion, setDesplazarConfirmacion] = useState(false);
  const [desplazarResultado, setDesplazarResultado] = useState(false);
  const confirmacionRef = useRef<HTMLDivElement | null>(null);
  const resultadoRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    let valor = "";
    try {
      valor = window.localStorage.getItem(CLAVE_ANONIMA) ?? "";
      if (!valor) {
        valor = typeof crypto !== "undefined"
          && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
        window.localStorage.setItem(CLAVE_ANONIMA, valor);
      }
    } catch {
      valor = `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
    }
    setIdAnonimo(valor);
  }, []);

  useEffect(() => {
    const guardada = leerSesion();
    if (guardada) {
      setSesion(guardada);
    }
  }, []);

  const cerrarSesion = useCallback(() => {
    borrarSesion();
    setSesion(null);
    setHistorial([]);
    setCargandoHistorial(false);
    setAvisoCuenta(null);
    setNombreVisible("");
  }, []);

  const obtenerSesionActiva = useCallback(async () => {
    if (!sesion) {
      return null;
    }
    const vigente = await sesionVigente(sesion);
    if (!vigente) {
      cerrarSesion();
      return null;
    }
    if (vigente.idToken !== sesion.idToken) {
      setSesion(vigente);
    }
    return vigente;
  }, [cerrarSesion, sesion]);

  const cargarHistorial = useCallback(async () => {
    if (!sesion) {
      return;
    }
    const activa = await obtenerSesionActiva();
    if (!activa) {
      return;
    }
    setCargandoHistorial(true);
    try {
      const respuesta = await fetch(`${API}/cuenta/planes`, {
        headers: { authorization: `Bearer ${activa.idToken}` },
      });
      if (respuesta.status === 401) {
        cerrarSesion();
        return;
      }
      const datos = await leerJson(respuesta);
      if (respuesta.ok && datos && typeof datos === "object") {
        const lista = (datos as { planes?: PlanHistorial[] }).planes;
        setHistorial(Array.isArray(lista) ? lista : []);
      }
    } catch {
      setAvisoCuenta("No fue posible cargar tu historial de planes.");
    } finally {
      setCargandoHistorial(false);
    }
  }, [cerrarSesion, obtenerSesionActiva, sesion]);

  const abrirPlanHistorial = useCallback(async (planId: string) => {
    if (!sesion) {
      return;
    }
    const activa = await obtenerSesionActiva();
    if (!activa) {
      return;
    }
    setAbriendoPlanId(planId);
    setAvisoCuenta(null);
    try {
      const respuesta = await fetch(
        `${API}/cuenta/planes?plan_id=${encodeURIComponent(planId)}`,
        { headers: { authorization: `Bearer ${activa.idToken}` } }
      );
      if (respuesta.status === 401) {
        cerrarSesion();
        return;
      }
      const datos = await leerJson(respuesta);
      const paquete = datos && typeof datos === "object"
        ? datos as {
            plan?: PlanCanasta;
            nota_redaccion?: string;
            trigger?: Trigger | null;
          }
        : null;
      if (!respuesta.ok || !paquete?.plan) {
        setAvisoCuenta("No fue posible abrir ese plan guardado.");
        return;
      }
      setPlan(paquete.plan);
      setTriggerPlan(paquete.trigger ?? null);
      setTriggerEdicion(paquete.trigger ?? null);
      setNotaPlan(paquete.nota_redaccion ?? "");
      setNotaBasePlan(paquete.nota_redaccion ?? "");
      setPreferenciaChat("");
      setPestana("canasta");
      setErrorResultado(null);
      setErrorPlan(null);
      setAvisoCuenta(null);
      setDesplazarResultado(true);
    } catch {
      setAvisoCuenta("No fue posible abrir ese plan guardado.");
    } finally {
      setAbriendoPlanId(null);
    }
  }, [cerrarSesion, obtenerSesionActiva, sesion]);

  const cargarPerfil = useCallback(async () => {
    if (!sesion) {
      return;
    }
    const activa = await obtenerSesionActiva();
    if (!activa) {
      return;
    }
    try {
      const respuesta = await fetch(`${API}/cuenta/perfil`, {
        headers: { authorization: `Bearer ${activa.idToken}` },
      });
      if (respuesta.status === 401) {
        cerrarSesion();
        return;
      }
      const datos = await leerJson(respuesta);
      if (!respuesta.ok || !datos || typeof datos !== "object") {
        return;
      }
      const perfil = (datos as {
        perfil?: {
          persona?: PerfilInicial["persona"];
          alergias?: string[];
          exclusiones?: string[];
          dias?: number;
          nota_menu?: string;
          nombre?: string;
        } | null;
      }).perfil;
      if (perfil && perfil.persona) {
        setPerfilInicial({
          persona: perfil.persona,
          alergias: perfil.alergias ?? [],
          exclusiones: perfil.exclusiones ?? [],
          dias: perfil.dias ?? 7,
        });
        setPerfilVersion((valor) => valor + 1);
        setNota(perfil.nota_menu ?? "");
        setNombreVisible(perfil.nombre ?? "");
      }
    } catch {
      setAvisoCuenta("No fue posible cargar tu perfil.");
    }
  }, [cerrarSesion, obtenerSesionActiva, sesion]);

  useEffect(() => {
    if (!sesion) {
      setHistorial([]);
      return;
    }
    void cargarPerfil();
    void cargarHistorial();
  }, [sesion?.idToken]);

  const iniciarSesionCuenta = useCallback(
    async (email: string, password: string): Promise<string | null> => {
      try {
        const nueva = await iniciarSesion(email, password);
        setSesion(nueva);
        setAvisoCuenta(null);
        return null;
      } catch (error) {
        return error instanceof Error
          ? error.message
          : "No fue posible iniciar sesion.";
      }
    },
    []
  );

  const guardarPerfilCuenta = useCallback(
    async (trigger: Trigger, notaMenu: string) => {
      if (!sesion) {
        return;
      }
      const activa = await obtenerSesionActiva();
      if (!activa) {
        setAvisoCuenta("Tu sesion expiro. Inicia sesion de nuevo.");
        return;
      }
      try {
        const respuesta = await fetch(`${API}/cuenta/perfil`, {
          method: "PUT",
          headers: {
            "content-type": "application/json",
            authorization: `Bearer ${activa.idToken}`,
          },
          body: JSON.stringify({
            persona: trigger.persona,
            alergias: trigger.alergias ?? [],
            exclusiones: trigger.exclusiones ?? [],
            dias: trigger.dias ?? 7,
            nota_menu: notaMenu,
            nombre: nombreVisible,
          }),
        });
        if (respuesta.status === 401) {
          cerrarSesion();
          return;
        }
        if (!respuesta.ok) {
          const datos = await leerJson(respuesta);
          const detalle = datos && typeof datos === "object"
            ? (datos as { motivo?: string; error?: string })
            : null;
          setAvisoCuenta(
            detalle?.motivo ??
              detalle?.error ??
              "No fue posible guardar tu perfil."
          );
          return;
        }
        setPerfilInicial({
          persona: trigger.persona,
          alergias: trigger.alergias ?? [],
          exclusiones: trigger.exclusiones ?? [],
          dias: trigger.dias ?? 7,
        });
        setAvisoCuenta(null);
      } catch {
        setAvisoCuenta("No fue posible guardar tu perfil.");
      }
    },
    [cerrarSesion, nombreVisible, obtenerSesionActiva, sesion]
  );

  const revisarTrigger = useCallback(async (trigger: Trigger) => {
    setRevisando(true);
    setErrorRevision(null);
    setRevision(null);
    setTriggerActivo(trigger);
    setErrorPlan(null);
    try {
      const activa = await obtenerSesionActiva();
      if (sesion && !activa) {
        setTriggerActivo(null);
        setRevision(null);
        setErrorRevision("Tu sesion expiro. Inicia sesion de nuevo.");
        return;
      }
      const cuerpo: Record<string, unknown> = {
        ...trigger,
        solo_revision: true,
      };
      if (!activa && idAnonimo) {
        cuerpo.alpha_code = idAnonimo;
      }
      const cabeceras: Record<string, string> = {
        "content-type": "application/json",
      };
      if (activa) {
        cabeceras.authorization = `Bearer ${activa.idToken}`;
      }
      const respuesta = await fetch(
        `${API}${activa ? "/cuenta/planes" : "/planes"}`,
        {
          method: "POST",
          headers: cabeceras,
          body: JSON.stringify(cuerpo),
        }
      );
      const datos = await leerJson(respuesta);
      if (respuesta.status === 401) {
        cerrarSesion();
        setTriggerActivo(null);
        setRevision(null);
        setErrorRevision("Tu sesion expiro. Inicia sesion de nuevo.");
        return;
      }
      if (respuesta.status === 403) {
        const detalle =
          datos && typeof datos === "object"
            ? (datos as { error?: string })
            : null;
        setTriggerActivo(null);
        setRevision(null);
        setErrorRevision(
          detalle?.error ?? "No fue posible validar el acceso. Recarga la pagina e intenta de nuevo."
        );
        return;
      }
      if (respuesta.status === 429) {
        const detalle =
          datos && typeof datos === "object"
            ? (datos as { error?: string })
            : null;
        setTriggerActivo(null);
        setRevision(null);
        setErrorRevision(
          detalle?.error ?? "Se agoto el cupo diario. Intenta de nuevo manana."
        );
        return;
      }
      if (!datos || (respuesta.status !== 400 && !respuesta.ok)) {
        throw new Error("respuesta no valida");
      }
      setRevision(datos as Revision);
      if (activa && (datos as Revision).estado === "valido") {
        void guardarPerfilCuenta(
          trigger, combinarNota(nota, preferenciaChat)
        );
      }
    } catch {
      setTriggerActivo(null);
      setRevision(null);
      setErrorRevision(
        "No fue posible revisar los datos con el servidor. Intenta de nuevo."
      );
    } finally {
      setRevisando(false);
    }
  }, [cerrarSesion, guardarPerfilCuenta, idAnonimo, nota,
      obtenerSesionActiva, preferenciaChat, sesion]);

  const solicitarPlan = useCallback(
    async (
      trigger: Trigger,
      extras: Record<string, unknown>
    ): Promise<ResultadoSolicitud> => {
      try {
        const activa = await obtenerSesionActiva();
        if (sesion && !activa) {
          return {
            ok: false,
            error: "Tu sesion expiro. Inicia sesion de nuevo.",
          };
        }
        const cuerpo: Record<string, unknown> = {
          ...trigger,
          ...extras,
        };
        if (!activa && idAnonimo) {
          cuerpo.alpha_code = idAnonimo;
        }
        const cabeceras: Record<string, string> = {
          "content-type": "application/json",
        };
        if (activa) {
          cabeceras.authorization = `Bearer ${activa.idToken}`;
        }
        const respuesta = await fetch(
          `${API}${activa ? "/cuenta/planes" : "/planes"}`,
          {
            method: "POST",
            headers: cabeceras,
            body: JSON.stringify(cuerpo),
          }
        );
        const datos = await leerJson(respuesta);
        const detalle =
          datos && typeof datos === "object"
            ? (datos as { motivo?: string; mensaje?: string; error?: string })
            : null;
        if (respuesta.status === 401) {
          cerrarSesion();
          return {
            ok: false,
            error: "Tu sesion expiro. Inicia sesion de nuevo.",
          };
        }
        if (respuesta.status === 429 || respuesta.status === 403) {
          return {
            ok: false,
            error:
              detalle?.error ??
              (respuesta.status === 429
                ? "Se agoto el cupo diario de planes o tokens. Intenta de nuevo manana."
                : "No fue posible validar el acceso. Recarga la pagina e intenta de nuevo."),
          };
        }
        if (respuesta.status === 400) {
          const detalle =
            datos && typeof datos === "object"
              ? (datos as { motivo?: string; mensaje?: string; error?: string })
              : null;
          return {
            ok: false,
            error:
              detalle?.motivo ??
              detalle?.mensaje ??
              "El servidor rechazo los datos del plan.",
          };
        }
        if (!respuesta.ok || !datos || typeof datos !== "object") {
          return {
            ok: false,
            error:
              detalle?.mensaje ??
              detalle?.error ??
              (respuesta.status === 504
                ? "El servidor tardo demasiado en generar el menu. Intenta de nuevo."
                : "No fue posible generar el plan. Intenta de nuevo."),
          };
        }
        return { ok: true, datos: datos as PlanCanasta };
      } catch {
        return {
          ok: false,
          error:
            "No fue posible conectar con el servidor. Revisa tu conexion e intenta de nuevo.",
        };
      }
    },
    [cerrarSesion, idAnonimo, obtenerSesionActiva, sesion]
  );

  const enviarMensaje = useCallback(
    async (texto: string): Promise<boolean> => {
      setErrorChat(null);
      setAvisoChat(null);
      setMensajesLocales([{ role: "user", content: texto }]);
      setEnviandoChat(true);
      try {
        const contexto = plan ? contextoDelPlan(plan) : null;
        const activa = await obtenerSesionActiva();
        const borradorPerfil: Partial<Trigger> | null =
          activa && perfilInicial
            ? {
                persona: perfilInicial.persona,
                alergias: perfilInicial.alergias ?? [],
                exclusiones: perfilInicial.exclusiones ?? [],
                dias: perfilInicial.dias ?? 7,
              }
            : null;
        const borrador: Partial<Trigger> | null =
          triggerActivo ?? triggerEdicion ?? triggerPlan ??
          borradorFormulario ?? borradorPerfil;
        if (sesion && !activa) {
          setMensajesLocales([]);
          setErrorChat("Tu sesion expiro. Inicia sesion de nuevo.");
          return true;
        }
        const cuerpo: Record<string, unknown> = {
          mensaje: texto,
          estado: { mensajes },
        };
        if (activa) {
          if (nombreVisible.trim()) {
            cuerpo.nombre = nombreVisible.trim();
          }
        } else if (idAnonimo) {
          cuerpo.alpha_code = idAnonimo;
        }
        if (contexto) {
          cuerpo.contexto_plan = contexto;
        }
        if (borrador) {
          cuerpo.contexto_borrador = {
            persona: borrador.persona,
            objetivo: borrador.objetivo,
            metas: borrador.metas,
            alergias: borrador.alergias,
            exclusiones: borrador.exclusiones,
            dias: borrador.dias,
          };
        }
        if (preferenciaChat) {
          cuerpo.contexto_borrador = {
            ...((cuerpo.contexto_borrador as Record<string, unknown>) ?? {}),
            preferencia: preferenciaChat,
          };
        }
        const cabeceras: Record<string, string> = {
          "content-type": "application/json",
        };
        if (activa) {
          cabeceras.authorization = `Bearer ${activa.idToken}`;
        }
        const respuesta = await fetch(
          `${API}${activa ? "/cuenta/conversacion" : "/conversacion"}`,
          {
            method: "POST",
            headers: cabeceras,
            body: JSON.stringify(cuerpo),
          }
        );
        const datos = (await leerJson(respuesta)) as RespuestaChat | null;
        if (respuesta.status === 401) {
          setMensajesLocales([]);
          cerrarSesion();
          setErrorChat("Tu sesion expiro. Inicia sesion de nuevo.");
          return true;
        }
        if (respuesta.status === 429 || respuesta.status === 403) {
          setMensajesLocales([]);
          setErrorChat(
            datos?.error ??
              (respuesta.status === 403
                ? "No fue posible validar el acceso. Recarga la pagina e intenta de nuevo."
                : activa
                  ? "Se alcanzo el cupo diario del servicio. Intenta de nuevo manana."
                  : "Se alcanzo el limite de mensajes de invitado o el cupo diario. Inicia sesion si tienes cuenta o intenta manana; como invitado tus datos no se guardan.")
          );
          return true;
        }
        if (!respuesta.ok || !datos) {
          setMensajesLocales([]);
          setErrorChat(
            datos?.error ??
              "No fue posible obtener respuesta del asistente. Intenta de nuevo."
          );
          return false;
        }
        const mensajesServidor = Array.isArray(datos.estado?.mensajes)
          ? datos.estado.mensajes
          : null;
        if (datos.rechazado) {
          if (mensajesServidor) {
            setMensajes(mensajesServidor);
          }
          setMensajesLocales([
            { role: "user", content: texto },
            { role: "assistant", content: datos.respuesta ?? "" },
          ]);
        } else if (mensajesServidor && mensajesServidor.length > 0) {
          setMensajes(mensajesServidor);
          setMensajesLocales([]);
        } else if (mensajesServidor) {
          setMensajes([]);
          setMensajesLocales([]);
          if (datos.respuesta) {
            setAvisoChat(datos.respuesta);
          }
        } else {
          setMensajes((previos) => [
            ...previos,
            { role: "user", content: texto },
            { role: "assistant", content: datos.respuesta ?? "" },
          ]);
          setMensajesLocales([]);
        }
        const preferenciaRecibida = typeof datos.preferencia === "string"
          ? datos.preferencia.trim()
          : "";
        const preferenciaEfectiva =
          preferenciaRecibida || preferenciaChat;
        const preferenciaCambiada =
          preferenciaEfectiva !== preferenciaChat;
        if (typeof datos.turnos === "number") {
          setTurnos(datos.turnos);
        } else if (mensajesServidor) {
          setTurnos(
            mensajesServidor.filter((mensaje) => mensaje.role === "user")
              .length
          );
        }
        if (datos.trigger && typeof datos.trigger === "object") {
          if (plan && triggerPlan) {
            const notaLigada = combinarNota(
              notaBasePlan, preferenciaEfectiva);
            setEnviandoChat(false);
            setActualizandoPlanChat(true);
            setAvisoChat("Actualizando tu plan con el cambio solicitado...");
            const resultado = await solicitarPlan(datos.trigger, {
              nota_redaccion: notaLigada,
            });
            setActualizandoPlanChat(false);
            if (!resultado.ok || !resultado.datos) {
              setAvisoChat(
                resultado.error ?? "No fue posible actualizar tu plan.");
              if (preferenciaRecibida) {
                setPreferenciaChat(preferenciaRecibida);
              }
            } else {
              setPlan(resultado.datos);
              setTriggerPlan(datos.trigger);
              setTriggerEdicion(datos.trigger);
              setNotaPlan(notaLigada);
              setPreferenciaChat(preferenciaEfectiva);
              setErrorResultado(null);
              setAvisoChat(null);
              setDesplazarResultado(true);
              if (preferenciaCambiada) {
                setPestana("menu");
              }
              if (sesion) {
                void guardarPerfilCuenta(datos.trigger, notaLigada);
                void cargarHistorial();
              }
            }
          } else {
            if (preferenciaRecibida) {
              setPreferenciaChat(preferenciaRecibida);
            }
            setDesplazarConfirmacion(true);
            void revisarTrigger(datos.trigger);
          }
        } else if (datos.revision && datos.revision.estado !== "valido") {
          setAvisoChat(
            datos.revision.motivo ??
              "El asistente no pudo preparar un plan valido con esos datos. Ajusta la informacion en la conversacion."
          );
        } else if (plan && triggerPlan && preferenciaRecibida &&
          preferenciaCambiada) {
          const notaLigada = combinarNota(
            notaBasePlan, preferenciaRecibida);
          setEnviandoChat(false);
          setActualizandoPlanChat(true);
          setAvisoChat("Actualizando tu menu con tu preferencia...");
          const resultado = await solicitarPlan(triggerPlan, {
            nota_redaccion: notaLigada,
            reintentar_narrativa: true,
            narrar_alternativa: plan.narrada ?? 0,
          });
          setActualizandoPlanChat(false);
          if (!resultado.ok || !resultado.datos) {
            setAvisoChat(
              resultado.error ?? "No fue posible actualizar tu menu.");
            setPreferenciaChat(preferenciaRecibida);
          } else {
            setPlan(resultado.datos);
            setNotaPlan(notaLigada);
            setPreferenciaChat(preferenciaRecibida);
            setErrorResultado(null);
            setAvisoChat(null);
            setPestana("menu");
            setDesplazarResultado(true);
            if (sesion) {
              void guardarPerfilCuenta(triggerPlan, notaLigada);
              void cargarHistorial();
            }
          }
        } else if (preferenciaRecibida) {
          setPreferenciaChat(preferenciaRecibida);
        }
        if (triggerActivo && revision?.estado === "valido") {
          setDesplazarConfirmacion(true);
        }
        return true;
      } catch {
        setMensajesLocales([]);
        setActualizandoPlanChat(false);
        setErrorChat(
          "No fue posible conectar con el asistente. Revisa tu conexion e intenta de nuevo."
        );
        return false;
      } finally {
        setEnviandoChat(false);
        setActualizandoPlanChat(false);
      }
    },
    [mensajes, plan, revisarTrigger, revision, borradorFormulario,
     cerrarSesion, idAnonimo, nombreVisible, obtenerSesionActiva, perfilInicial,
     sesion, triggerActivo, triggerEdicion, triggerPlan, preferenciaChat,
     notaBasePlan, solicitarPlan, guardarPerfilCuenta, cargarHistorial]
  );

  const optimizar = useCallback(async () => {
    if (!triggerActivo || enviandoPlan) {
      return;
    }
    setEnviandoPlan(true);
    setErrorPlan(null);
    setErrorResultado(null);
    const notaBase = nota;
    const notaEfectiva = combinarNota(notaBase, preferenciaChat);
    const triggerUsado = triggerActivo;
    const resultado = await solicitarPlan(triggerUsado, {
      nota_redaccion: notaEfectiva,
    });
    setEnviandoPlan(false);
    if (!resultado.ok || !resultado.datos) {
      setErrorPlan(resultado.error ?? "No fue posible generar el plan.");
      return;
    }
    setPlan(resultado.datos);
    setTriggerPlan(triggerUsado);
    setNotaBasePlan(notaBase);
    setNotaPlan(notaEfectiva);
    setPestana("canasta");
    setDesplazarResultado(true);
    setTriggerActivo(null);
    setRevision(null);
    setNota("");
    if (sesion) {
      void guardarPerfilCuenta(triggerUsado, notaEfectiva);
      void cargarHistorial();
    }
  }, [cargarHistorial, enviandoPlan, guardarPerfilCuenta, nota,
      preferenciaChat, sesion, solicitarPlan, triggerActivo]);

  function volverAEditar() {
    if (triggerActivo) {
      setTriggerEdicion(triggerActivo);
      setEdicionId((valor) => valor + 1);
    }
    setTriggerActivo(null);
    setRevision(null);
    setErrorPlan(null);
    setErrorRevision(null);
  }

  function editarDesdePlan() {
    if (triggerPlan) {
      setTriggerEdicion(triggerPlan);
      setEdicionId((valor) => valor + 1);
      setNota(notaPlan);
      setPreferenciaChat("");
    }
    setErrorResultado(null);
  }

  async function usarAlternativa(indice: number) {
    if (
      !triggerPlan ||
      cargandoAlternativa !== null ||
      reintentandoNarrativa
    ) {
      return;
    }
    setCargandoAlternativa(indice);
    setErrorResultado(null);
    const resultado = await solicitarPlan(triggerPlan, {
      narrar_alternativa: indice,
      nota_redaccion: notaPlan,
    });
    setCargandoAlternativa(null);
    if (!resultado.ok || !resultado.datos) {
      setErrorResultado(
        resultado.error ?? "No fue posible preparar esa canasta."
      );
      return;
    }
    setPlan(resultado.datos);
    setPestana("canasta");
    if (sesion) {
      void cargarHistorial();
    }
  }

  async function reintentarNarrativa() {
    if (
      !triggerPlan ||
      !plan ||
      cargandoAlternativa !== null ||
      reintentandoNarrativa
    ) {
      return;
    }
    setReintentandoNarrativa(true);
    setErrorResultado(null);
    const resultado = await solicitarPlan(triggerPlan, {
      nota_redaccion: notaPlan,
      reintentar_narrativa: true,
      narrar_alternativa: plan.narrada ?? 0,
    });
    setReintentandoNarrativa(false);
    if (!resultado.ok || !resultado.datos) {
      setErrorResultado(
        resultado.error ?? "No fue posible reintentar la narrativa."
      );
      return;
    }
    setPlan(resultado.datos);
    if (sesion) {
      void cargarHistorial();
    }
  }

  function manejarTecladoPestanas(
    evento: React.KeyboardEvent<HTMLDivElement>
  ) {
    const indiceActual = PESTANAS.findIndex(
      (pestanaActual) => pestanaActual.id === pestana
    );
    let indiceNuevo = indiceActual;
    if (evento.key === "ArrowRight") {
      indiceNuevo = (indiceActual + 1) % PESTANAS.length;
    } else if (evento.key === "ArrowLeft") {
      indiceNuevo =
        (indiceActual - 1 + PESTANAS.length) % PESTANAS.length;
    } else if (evento.key === "Home") {
      indiceNuevo = 0;
    } else if (evento.key === "End") {
      indiceNuevo = PESTANAS.length - 1;
    } else {
      return;
    }
    evento.preventDefault();
    const nueva = PESTANAS[indiceNuevo].id;
    setPestana(nueva);
    const boton = document.getElementById(`pestana-${nueva}`);
    if (boton) {
      boton.focus();
    }
  }

  const mensajesVisibles = [...mensajes, ...mensajesLocales].map((mensaje) =>
    mensaje.role === "user"
      ? { ...mensaje, content: quitarDelimitador(mensaje.content) }
      : mensaje
  );

  const confirmaTrigger =
    triggerActivo && revision && revision.estado === "valido";
  const rechazoTrigger =
    triggerActivo && revision && revision.estado !== "valido";
  const infactible = plan ? esInfactible(plan) : false;
  const accionesPlanOcupadas =
    cargandoAlternativa !== null || reintentandoNarrativa;

  useEffect(() => {
    if (!desplazarConfirmacion || !revision) {
      return;
    }
    if (confirmaTrigger) {
      confirmacionRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    }
    setDesplazarConfirmacion(false);
  }, [confirmacionRef, confirmaTrigger, desplazarConfirmacion, revision]);

  useEffect(() => {
    if (desplazarResultado && plan && !enviandoPlan) {
      resultadoRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
      setDesplazarResultado(false);
    }
  }, [desplazarResultado, enviandoPlan, plan, resultadoRef]);

  return (
    <main id="contenido" className="contenedor pagina">
      <div className="cabecera-pagina">
        <div className="cabecera-pagina-texto">
          <p className="sobrelinea">Planificador</p>
          <h1>Arma tu canasta semanal</h1>
          <p className="texto-suave">
            Elige un objetivo o conversa con el asistente. El optimizador
            calcula la canasta; el asistente solo conversa contigo.
          </p>
        </div>
        <Link className="boton boton-secundario" href="/">
          Ver precios de Lima
        </Link>
      </div>

      <CuentaBarra
        sesion={sesion}
        nombreVisible={nombreVisible}
        onNombreVisible={setNombreVisible}
        onIniciar={iniciarSesionCuenta}
        onCerrar={cerrarSesion}
        historial={historial}
        cargandoHistorial={cargandoHistorial}
        onAbrirPlan={(planId) => void abrirPlanHistorial(planId)}
        abriendoPlanId={abriendoPlanId}
        avisoCuenta={avisoCuenta}
      />

      {errorRevision && (
        <div className="aviso aviso-error" role="alert">
          <p>{errorRevision}</p>
        </div>
      )}

      <MosaicoObjetivos
        onRevisar={(trigger) => void revisarTrigger(trigger)}
        deshabilitado={revisando || enviandoPlan}
        triggerEdicion={triggerEdicion}
        edicionId={edicionId}
        perfilInicial={perfilInicial}
        perfilVersion={perfilVersion}
        onCambio={setBorradorFormulario}
      />

      {revisando && (
        <div
          className="tarjeta esqueleto"
          aria-busy="true"
          role="status"
          aria-live="polite"
        >
          <p className="sr-only">Revisando los datos con el servidor...</p>
          <div
            className="esqueleto-linea esqueleto-linea-corta"
            aria-hidden="true"
          />
          <div
            className="esqueleto-linea esqueleto-linea-media"
            aria-hidden="true"
          />
          <div className="esqueleto-bloque" aria-hidden="true" />
        </div>
      )}

      {!revisando && confirmaTrigger && triggerActivo && revision && (
        <div ref={confirmacionRef}>
          <Confirmacion
            trigger={triggerActivo}
            revision={revision}
            nota={nota}
            preferenciaChat={preferenciaChat}
            onNota={setNota}
            onConfirmar={() => void optimizar()}
            onVolver={volverAEditar}
            enviando={enviandoPlan}
            error={errorPlan}
          />
        </div>
      )}

      {!revisando && rechazoTrigger && revision && (
        <section className="tarjeta" aria-label="Revision rechazada">
          <div className="aviso aviso-error" role="alert">
            <h2>No es posible optimizar con estos datos</h2>
            <p>
              {revision.motivo ??
                "El validador rechazo los datos declarados."}
            </p>
          </div>
          <div className="acciones">
            <button
              type="button"
              className="boton boton-secundario"
              onClick={volverAEditar}
            >
              Volver a editar
            </button>
          </div>
        </section>
      )}

      <div
        className={`planificador-columnas${
          plan || enviandoPlan ? " con-plan" : ""
        }`}
      >
        <div className="planificador-chat-columna">
          <Chat
            mensajes={mensajesVisibles}
            turnos={turnos}
            enviando={enviandoChat}
            actualizando={actualizandoPlanChat}
            error={errorChat}
            onEnviar={enviarMensaje}
            sinLimiteTurnos={Boolean(sesion)}
          />
          {avisoChat && (
            <div className="aviso aviso-advertencia" role="alert">
              <p>{avisoChat}</p>
            </div>
          )}
        </div>

        <div className="planificador-plan-columna">
          {enviandoPlan && (
            <div
              className="tarjeta esqueleto"
              aria-busy="true"
              role="status"
              aria-live="polite"
            >
              <p className="sr-only">
                Optimizando la canasta y redactando el menu...
              </p>
              <div
                className="esqueleto-linea esqueleto-linea-corta"
                aria-hidden="true"
              />
              <div className="esqueleto-bloque" aria-hidden="true" />
              <div className="esqueleto-bloque" aria-hidden="true" />
            </div>
          )}

          {plan && !enviandoPlan && (
            <section
              ref={resultadoRef}
              className="panel-resultado plan-resultado-columna"
              aria-label="Resultado del plan"
            >
          <div className="tarjeta">
            <div className="seccion-encabezado">
              <p className="sobrelinea">Resultado</p>
              <h2>Tu plan semanal</h2>
              {plan.objetivo && (
                <p className="texto-s texto-suave">
                  Objetivos:{" "}
                  {(plan.objetivos ?? [plan.objetivo])
                    .map((item) => OBJETIVOS_ETIQUETA[item] ?? item)
                    .join(" + ")}
                </p>
              )}
            </div>

            {(plan.aviso_datos ||
              (typeof plan.edad_datos === "number" &&
                plan.edad_datos >= 1)) && (
              <AvisoDatos
                edadDias={plan.edad_datos}
                texto={plan.aviso_datos ?? undefined}
              />
            )}

            {infactible ? (
              <div className="panel-resultado">
                <div className="aviso aviso-advertencia" role="alert">
                  <h3>Sin canasta factible con estas metas</h3>
                  <p>
                    {plan.mensaje ??
                      "El optimizador no encontro una canasta que cumpla las metas."}
                  </p>
                  {plan.conflicto && (
                    <ul className="lista-simple">
                      {plan.conflicto.objetivo && (
                        <li>
                          Objetivo:{" "}
                          {OBJETIVOS_ETIQUETA[plan.conflicto.objetivo] ??
                            plan.conflicto.objetivo}
                        </li>
                      )}
                      {plan.conflicto.metas &&
                        typeof plan.conflicto.metas === "object" && (
                          <li>
                            Metas declaradas:{" "}
                            {Object.entries(
                              plan.conflicto.metas as Record<
                                string,
                                { operador?: string; valor_dia?: number }
                              >
                            )
                              .map(
                                ([nutriente, meta]) =>
                                  `${nutriente} ${meta.operador ?? ""} ${
                                    meta.valor_dia ?? ""
                                  } ${NUTRIENTES_UNIDAD[nutriente] ?? ""}`
                              )
                              .join("; ")}
                          </li>
                        )}
                    </ul>
                  )}
                  <p>
                    Ajusta los objetivos o las metas en la conversacion o desde
                    el formulario.
                  </p>
                </div>
              </div>
            ) : (
              <>
                {errorResultado && (
                  <div className="aviso aviso-error" role="alert">
                    <p>{errorResultado}</p>
                  </div>
                )}
                <div
                  className="pestanas"
                  role="tablist"
                  aria-label="Vistas del plan"
                  onKeyDown={manejarTecladoPestanas}
                >
                  {PESTANAS.map((opcion) => (
                    <button
                      key={opcion.id}
                      type="button"
                      role="tab"
                      id={`pestana-${opcion.id}`}
                      className="pestana"
                      aria-selected={pestana === opcion.id}
                      aria-controls={`panel-${opcion.id}`}
                      tabIndex={pestana === opcion.id ? 0 : -1}
                      onClick={() => setPestana(opcion.id)}
                      disabled={accionesPlanOcupadas && pestana !== opcion.id}
                    >
                      {opcion.etiqueta}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>

          {!infactible && (
            <div
              role="tabpanel"
              id={`panel-${pestana}`}
              aria-labelledby={`pestana-${pestana}`}
              tabIndex={0}
              className="panel-resultado"
            >
              {pestana === "canasta" && <CanastaVista plan={plan} />}
              {pestana === "menu" && (
                <MenuSemanal
                  menu={plan.menu}
                  alimentos={plan.alimentos ?? []}
                  nota={notaPlan}
                  onReintentarNarrativa={() => void reintentarNarrativa()}
                  reintentando={reintentandoNarrativa}
                />
              )}
              {pestana === "alternativas" && (
                <Alternativas
                  plan={plan}
                  onUsar={(indice) => void usarAlternativa(indice)}
                  cargando={cargandoAlternativa !== null}
                  indiceCargando={cargandoAlternativa}
                />
              )}
            </div>
          )}

          <div className="acciones">
            {triggerPlan && (
              <button
                type="button"
                className="boton boton-secundario"
                onClick={editarDesdePlan}
                disabled={accionesPlanOcupadas}
              >
                Ajustar datos
              </button>
            )}
          </div>
        </section>
      )}
        </div>
      </div>
    </main>
  );
}
