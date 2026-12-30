"use client";

import { useEffect, useId, useState } from "react";

import type { PersonaTrigger, Trigger } from "./Chat";

export const PERFIL_INICIAL: PersonaTrigger = {
  edad: 30,
  sexo: "varon",
  peso_kg: 70,
  estatura_cm: 170,
  actividad: "moderado",
};

export type PerfilInicial = {
  persona: PersonaTrigger;
  alergias?: string[];
  exclusiones?: string[];
  dias?: number;
};

type ObjetivoMosaico = {
  tipo: string;
  titulo: string;
  descripcion: string;
  efecto: string;
};

const OBJETIVOS_MOSAICO: ObjetivoMosaico[] = [
  {
    tipo: "min_costo",
    titulo: "Ahorrar",
    descripcion: "Minimiza el costo semanal de la canasta.",
    efecto: "Baja el costo manteniendo toda la nutricion.",
  },
  {
    tipo: "max_proteina",
    titulo: "Mas proteina",
    descripcion: "Eleva la proteina con meta sugerida de 2.0 g/kg.",
    efecto: "Meta limitada al maximo seguro de 2.2 g/kg.",
  },
  {
    tipo: "max_hierro",
    titulo: "Mas hierro",
    descripcion: "Asegura el hierro diario dentro del techo seguro.",
    efecto: "Meta derivada de tu requerimiento diario.",
  },
  {
    tipo: "min_calorias",
    titulo: "Menos calorias",
    descripcion: "Aplica un deficit seguro de 10 % (maximo 15 %).",
    efecto: "Solo para adultos, con piso de seguridad.",
  },
  {
    tipo: "min_carbohidrato",
    titulo: "Menos carbohidratos",
    descripcion: "Reduce carbohidratos respetando el piso de seguridad.",
    efecto: "Meta derivada del requerimiento, nunca bajo el piso seguro.",
  },
  {
    tipo: "min_grasa",
    titulo: "Menos grasa",
    descripcion: "Reduce grasa respetando el piso de seguridad.",
    efecto: "Meta igual al requerimiento diario y su piso seguro.",
  },
];

export function triggerDeMosaico(tipo: string | string[]): Trigger {
  const objetivos = (Array.isArray(tipo) ? tipo : [tipo]).filter(Boolean);
  const seleccion = objetivos.length > 0 ? objetivos : ["min_costo"];
  return {
    persona: { ...PERFIL_INICIAL },
    objetivo: { tipo: seleccion[0], tipos: seleccion },
    alergias: [],
    exclusiones: [],
    dias: 7,
  };
}

type Campos = {
  edad: string;
  sexo: PersonaTrigger["sexo"];
  peso_kg: string;
  estatura_cm: string;
  actividad: PersonaTrigger["actividad"];
  objetivos: string[];
  alergias: string;
  exclusiones: string;
};

const CAMPOS_INICIALES: Campos = {
  edad: String(PERFIL_INICIAL.edad),
  sexo: PERFIL_INICIAL.sexo,
  peso_kg: String(PERFIL_INICIAL.peso_kg),
  estatura_cm: String(PERFIL_INICIAL.estatura_cm),
  actividad: PERFIL_INICIAL.actividad,
  objetivos: ["min_costo"],
  alergias: "",
  exclusiones: "",
};

function separarLista(texto: string): string[] {
  return Array.from(
    new Set(
      texto
        .split(",")
        .map((parte) => parte.trim())
        .filter(Boolean)
    )
  );
}

function camposDesdeTrigger(trigger: Trigger): Campos {
  const tipos = Array.isArray(trigger.objetivo.tipos)
    && trigger.objetivo.tipos.length > 0
    ? trigger.objetivo.tipos
    : [trigger.objetivo.tipo || "min_costo"];
  return {
    edad: String(trigger.persona.edad),
    sexo: trigger.persona.sexo,
    peso_kg: String(trigger.persona.peso_kg),
    estatura_cm: String(trigger.persona.estatura_cm),
    actividad: trigger.persona.actividad,
    objetivos: tipos,
    alergias: (trigger.alergias ?? []).join(", "),
    exclusiones: (trigger.exclusiones ?? []).join(", "),
  };
}

type ResultadoValidacion = {
  errores: Record<string, string>;
  trigger: Trigger | null;
};

function validarCampos(campos: Campos, dias: number = 7): ResultadoValidacion {
  const errores: Record<string, string> = {};
  const edad = Number(campos.edad);
  if (!Number.isFinite(edad) || !Number.isInteger(edad) || edad < 1 || edad > 100) {
    errores.edad = "Ingresa una edad entera entre 1 y 100.";
  }
  const peso = Number(campos.peso_kg);
  if (!Number.isFinite(peso) || peso < 5 || peso > 250) {
    errores.peso_kg = "Ingresa un peso entre 5 y 250 kg.";
  }
  const estatura = Number(campos.estatura_cm);
  if (!Number.isFinite(estatura) || estatura < 60 || estatura > 230) {
    errores.estatura_cm = "Ingresa una estatura entre 60 y 230 cm.";
  }
  const objetivos = Array.from(new Set(campos.objetivos));
  if (objetivos.length === 0) {
    errores.objetivo = "Selecciona al menos un objetivo.";
  }
  if (objetivos.includes("min_calorias") && Number.isFinite(edad) && edad < 18) {
    errores.objetivo = "El deficit calorico solo aplica a adultos.";
  }
  if (Object.keys(errores).length > 0) {
    return { errores, trigger: null };
  }
  return {
    errores,
    trigger: {
      persona: {
        edad: Number(campos.edad),
        sexo: campos.sexo,
        peso_kg: Number(campos.peso_kg),
        estatura_cm: Number(campos.estatura_cm),
        actividad: campos.actividad,
      },
      objetivo: { tipo: objetivos[0], tipos: objetivos },
      alergias: separarLista(campos.alergias),
      exclusiones: separarLista(campos.exclusiones),
      dias: Number.isInteger(dias) && dias >= 1 && dias <= 14 ? dias : 7,
    },
  };
}

type Props = {
  onRevisar: (trigger: Trigger) => void;
  deshabilitado: boolean;
  triggerEdicion: Trigger | null;
  edicionId: number;
  perfilInicial?: PerfilInicial | null;
  perfilVersion?: number;
  onCambio?: (trigger: Trigger | null) => void;
};

export default function MosaicoObjetivos({
  onRevisar,
  deshabilitado,
  triggerEdicion,
  edicionId,
  perfilInicial = null,
  perfilVersion = 0,
  onCambio,
}: Props) {
  const idBase = useId();
  const [abierto, setAbierto] = useState(false);
  const [seleccionados, setSeleccionados] = useState<string[]>(["min_costo"]);
  const [campos, setCampos] = useState<Campos>(CAMPOS_INICIALES);
  const [dias, setDias] = useState(7);
  const [errores, setErrores] = useState<Record<string, string>>({});
  const [intentoEnvio, setIntentoEnvio] = useState(false);

  useEffect(() => {
    if (edicionId > 0 && triggerEdicion) {
      const desde = camposDesdeTrigger(triggerEdicion);
      setCampos(desde);
      setSeleccionados(desde.objetivos);
      setDias(triggerEdicion.dias ?? 7);
      setErrores({});
      setIntentoEnvio(false);
      setAbierto(true);
    }
  }, [edicionId, triggerEdicion]);

  useEffect(() => {
    if (perfilVersion <= 0 || !perfilInicial) {
      return;
    }
    const persona = perfilInicial.persona;
    setCampos((previos) => ({
      ...previos,
      edad: String(persona.edad),
      sexo: persona.sexo,
      peso_kg: String(persona.peso_kg),
      estatura_cm: String(persona.estatura_cm),
      actividad: persona.actividad,
      alergias: (perfilInicial.alergias ?? []).join(", "),
      exclusiones: (perfilInicial.exclusiones ?? []).join(", "),
    }));
    setDias(perfilInicial.dias ?? 7);
  }, [perfilInicial, perfilVersion]);

  useEffect(() => {
    if (!onCambio) {
      return;
    }
    const resultado = validarCampos(
      { ...campos, objetivos: seleccionados }, dias);
    onCambio(resultado.trigger);
  }, [campos, dias, onCambio, seleccionados]);

  function alternarObjetivo(tipo: string) {
    setSeleccionados((previos) => {
      if (previos.includes(tipo)) {
        return previos.filter((item) => item !== tipo);
      }
      return [...previos, tipo];
    });
    setCampos((previos) => {
      const actual = previos.objetivos.includes(tipo)
        ? previos.objetivos.filter((item) => item !== tipo)
        : [...previos.objetivos, tipo];
      return { ...previos, objetivos: actual };
    });
  }

  function actualizar<K extends keyof Campos>(campo: K, valor: Campos[K]) {
    setCampos((previos) => ({ ...previos, [campo]: valor }));
    if (errores[campo]) {
      setErrores((previos) => {
        const copia = { ...previos };
        delete copia[campo as string];
        return copia;
      });
    }
  }

  function enviarAvanzado(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    revisarMosaico();
  }

  function revisarMosaico() {
    setIntentoEnvio(true);
    const resultado = validarCampos(
      { ...campos, objetivos: seleccionados }, dias);
    setErrores(resultado.errores);
    if (resultado.trigger) {
      onRevisar(resultado.trigger);
    }
  }

  function errorId(campo: string): string {
    return `${idBase}-error-${campo}`;
  }

  function describirError(campo: string): string | undefined {
    return errores[campo] ? errorId(campo) : undefined;
  }

  function mostrarError(campo: string) {
    if (!errores[campo]) {
      return null;
    }
    return (
      <p className="campo-error" id={errorId(campo)} role="alert">
        {errores[campo]}
      </p>
    );
  }

  const objetivosSeleccionados = OBJETIVOS_MOSAICO.filter((objetivo) =>
    seleccionados.includes(objetivo.tipo)
  );

  return (
    <section className="tarjeta" aria-label="Elegir objetivo del plan">
      <div className="seccion-encabezado">
        <p className="sobrelinea">Paso 1</p>
        <h2>Elige como optimizar tu canasta</h2>
        <p className="texto-s texto-suave">
          Elige uno o varios objetivos y pulsa revisar. El optimizador siempre
          minimiza el costo y aplica tus metas nutricionales. Si quieres
          cambiar el perfil inicial (30 anos, 70 kg, 170 cm y actividad
          moderada), abre Mis datos.
        </p>
      </div>

      <div className="mosaico">
        {OBJETIVOS_MOSAICO.map((objetivo) => {
          const activo = seleccionados.includes(objetivo.tipo);
          return (
            <button
              key={objetivo.tipo}
              type="button"
              className="tarjeta-objetivo"
              aria-pressed={activo}
              onClick={() => alternarObjetivo(objetivo.tipo)}
              disabled={deshabilitado}
            >
              <span className="tarjeta-titulo">{objetivo.titulo}</span>
              <span className="tarjeta-descripcion">{objetivo.descripcion}</span>
              <span className="tarjeta-efecto">{objetivo.efecto}</span>
            </button>
          );
        })}
      </div>

      <div className="acciones">
        <button
          type="button"
          className="boton boton-primario"
          onClick={revisarMosaico}
          disabled={deshabilitado || objetivosSeleccionados.length === 0}
        >
          Revisar {objetivosSeleccionados.length === 1
            ? "1 objetivo"
            : `${objetivosSeleccionados.length} objetivos`}
        </button>
        <p className="texto-s texto-suave">
          {objetivosSeleccionados.length > 0
            ? objetivosSeleccionados.map((item) => item.titulo).join(" + ")
            : "Selecciona al menos un objetivo."}
        </p>
      </div>

      <details
        className="avanzado"
        open={abierto}
        onToggle={(evento) => setAbierto(evento.currentTarget.open)}
      >
        <summary>Mis datos (opcional: edad, sexo, peso, estatura y actividad)</summary>
        <form
          className="formulario-rejilla"
          onSubmit={enviarAvanzado}
          noValidate
          aria-label="Formulario de datos personales"
        >
          <div className="campo">
            <label htmlFor={`${idBase}-edad`}>Edad (anos)</label>
            <input
              id={`${idBase}-edad`}
              name="edad"
              type="number"
              inputMode="numeric"
              min={1}
              max={100}
              step={1}
              value={campos.edad}
              onChange={(evento) => actualizar("edad", evento.target.value)}
              aria-invalid={errores.edad ? true : undefined}
              aria-describedby={describirError("edad")}
              disabled={deshabilitado}
            />
            {mostrarError("edad")}
          </div>

          <div className="campo">
            <label htmlFor={`${idBase}-sexo`}>Sexo</label>
            <select
              id={`${idBase}-sexo`}
              name="sexo"
              value={campos.sexo}
              onChange={(evento) =>
                actualizar("sexo", evento.target.value as PersonaTrigger["sexo"])
              }
              disabled={deshabilitado}
            >
              <option value="varon">Varon</option>
              <option value="mujer">Mujer</option>
            </select>
          </div>

          <div className="campo">
            <label htmlFor={`${idBase}-peso`}>Peso (kg)</label>
            <input
              id={`${idBase}-peso`}
              name="peso_kg"
              type="number"
              inputMode="decimal"
              min={5}
              max={250}
              step={0.1}
              value={campos.peso_kg}
              onChange={(evento) =>
                actualizar("peso_kg", evento.target.value)
              }
              aria-invalid={errores.peso_kg ? true : undefined}
              aria-describedby={describirError("peso_kg")}
              disabled={deshabilitado}
            />
            {mostrarError("peso_kg")}
          </div>

          <div className="campo">
            <label htmlFor={`${idBase}-estatura`}>Estatura (cm)</label>
            <input
              id={`${idBase}-estatura`}
              name="estatura_cm"
              type="number"
              inputMode="decimal"
              min={60}
              max={230}
              step={0.1}
              value={campos.estatura_cm}
              onChange={(evento) =>
                actualizar("estatura_cm", evento.target.value)
              }
              aria-invalid={errores.estatura_cm ? true : undefined}
              aria-describedby={describirError("estatura_cm")}
              disabled={deshabilitado}
            />
            {mostrarError("estatura_cm")}
          </div>

          <div className="campo">
            <label htmlFor={`${idBase}-actividad`}>Actividad fisica</label>
            <select
              id={`${idBase}-actividad`}
              name="actividad"
              value={campos.actividad}
              onChange={(evento) =>
                actualizar(
                  "actividad",
                  evento.target.value as PersonaTrigger["actividad"]
                )
              }
              disabled={deshabilitado}
            >
              <option value="sedentario">Sedentario</option>
              <option value="ligero">Ligero</option>
              <option value="moderado">Moderado</option>
              <option value="alto">Alto</option>
            </select>
          </div>

          <details className="avanzado campo-ancho">
            <summary>Alergias o exclusiones (opcional)</summary>
            <div className="formulario-rejilla">
              <div className="campo campo-ancho">
                <label htmlFor={`${idBase}-alergias`}>
                  Alergias (separadas por coma)
                </label>
                <input
                  id={`${idBase}-alergias`}
                  name="alergias"
                  type="text"
                  value={campos.alergias}
                  onChange={(evento) =>
                    actualizar("alergias", evento.target.value)
                  }
                  placeholder="Ej. mani, mariscos"
                  autoComplete="off"
                  disabled={deshabilitado}
                />
              </div>
              <div className="campo campo-ancho">
                <label htmlFor={`${idBase}-exclusiones`}>
                  Exclusiones (alimentos o grupos, separados por coma)
                </label>
                <input
                  id={`${idBase}-exclusiones`}
                  name="exclusiones"
                  type="text"
                  value={campos.exclusiones}
                  onChange={(evento) =>
                    actualizar("exclusiones", evento.target.value)
                  }
                  placeholder="Ej. cerdo, lacteos"
                  autoComplete="off"
                  disabled={deshabilitado}
                />
              </div>
            </div>
          </details>

          {errores.objetivo && (
            <div className="campo-ancho">{mostrarError("objetivo")}</div>
          )}

          {intentoEnvio && Object.keys(errores).length > 0 && (
            <div className="campo-ancho">
              <div className="aviso aviso-error" role="alert">
                <p>Revisa los campos marcados antes de continuar.</p>
              </div>
            </div>
          )}

          <div className="acciones campo-ancho">
            <button
              type="submit"
              className="boton boton-primario"
              disabled={deshabilitado}
            >
              Revisar datos
            </button>
          </div>
        </form>
      </details>

      <p className="texto-xs texto-suave">
        El optimizador calcula; el asistente solo conversa contigo.
      </p>
    </section>
  );
}
