"use client";

import { useEffect, useId, useState } from "react";

import type { MetaTrigger, PersonaTrigger, Trigger } from "./Chat";

export const PERFIL_INICIAL: PersonaTrigger = {
  edad: 30,
  sexo: "varon",
  peso_kg: 70,
  estatura_cm: 170,
  actividad: "moderado",
};

export const PRESUPUESTO_INICIAL = 150;

type ObjetivoMosaico = {
  tipo: string;
  titulo: string;
  descripcion: string;
  efecto: string;
  metas?: MetaTrigger[];
};

const OBJETIVOS_MOSAICO: ObjetivoMosaico[] = [
  {
    tipo: "min_costo",
    titulo: "Ahorrar",
    descripcion: "Minimiza el costo semanal de la canasta.",
    efecto: "Bajara el costo manteniendo toda la nutricion.",
  },
  {
    tipo: "max_proteina",
    titulo: "Mas proteina",
    descripcion: "Maximiza la proteina dentro de tu presupuesto.",
    efecto: "Meta sugerida de 2.0 g/kg de peso, limitada al maximo seguro.",
    metas: [
      {
        nutriente: "proteina",
        operador: ">=",
        valor: 2.0,
        base: "g_por_kg_peso",
      },
    ],
  },
  {
    tipo: "max_hierro",
    titulo: "Mas hierro",
    descripcion: "Maximiza el hierro dentro de tu presupuesto.",
    efecto: "Meta derivada de tu requerimiento diario y su techo seguro.",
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

export function triggerDeMosaico(tipo: string): Trigger {
  const objetivo = OBJETIVOS_MOSAICO.find((item) => item.tipo === tipo);
  return {
    persona: {
      ...PERFIL_INICIAL,
      embarazo: false,
      lactancia: false,
      condiciones_medicas: [],
    },
    objetivo: { tipo },
    ...(objetivo?.metas ? { metas: objetivo.metas } : {}),
    presupuesto_semanal: PRESUPUESTO_INICIAL,
    alergias: [],
    exclusiones: [],
    dias: 7,
  };
}

type ObjetivoFormulario = {
  valor: string;
  etiqueta: string;
  nutriente: string | null;
  operador: ">=" | "<=" | null;
};

const OBJETIVOS_FORMULARIO: ObjetivoFormulario[] = [
  { valor: "min_costo", etiqueta: "Ahorrar (minimo costo)", nutriente: null, operador: null },
  { valor: "max_proteina", etiqueta: "Mas proteina", nutriente: "proteina", operador: ">=" },
  { valor: "max_hierro", etiqueta: "Mas hierro", nutriente: "hierro", operador: ">=" },
  { valor: "max_calcio", etiqueta: "Mas calcio", nutriente: "calcio", operador: ">=" },
  { valor: "max_vitamina_a", etiqueta: "Mas vitamina A", nutriente: "vitamina_a", operador: ">=" },
  { valor: "max_vitamina_c", etiqueta: "Mas vitamina C", nutriente: "vitamina_c", operador: ">=" },
  { valor: "min_carbohidrato", etiqueta: "Menos carbohidratos", nutriente: "carbohidrato", operador: "<=" },
  { valor: "min_grasa", etiqueta: "Menos grasa", nutriente: "grasa", operador: "<=" },
];

const NUTRIENTES_META: { valor: string; etiqueta: string }[] = [
  { valor: "kcal", etiqueta: "Energia (kcal)" },
  { valor: "proteina", etiqueta: "Proteina (g)" },
  { valor: "grasa", etiqueta: "Grasa (g)" },
  { valor: "carbohidrato", etiqueta: "Carbohidrato (g)" },
  { valor: "hierro", etiqueta: "Hierro (mg)" },
  { valor: "calcio", etiqueta: "Calcio (mg)" },
  { valor: "vitamina_a", etiqueta: "Vitamina A (mcg)" },
  { valor: "vitamina_c", etiqueta: "Vitamina C (mg)" },
];

type Campos = {
  edad: string;
  sexo: PersonaTrigger["sexo"];
  peso_kg: string;
  estatura_cm: string;
  actividad: PersonaTrigger["actividad"];
  objetivo: string;
  metaNutriente: string;
  metaOperador: ">=" | "<=";
  metaValor: string;
  metaBase: MetaTrigger["base"];
  presupuesto: string;
  alergias: string;
  exclusiones: string;
  embarazo: boolean;
  lactancia: boolean;
  condicionesMedicas: string;
  metasExtra: MetaTrigger[];
};

const CAMPOS_INICIALES: Campos = {
  edad: String(PERFIL_INICIAL.edad),
  sexo: PERFIL_INICIAL.sexo,
  peso_kg: String(PERFIL_INICIAL.peso_kg),
  estatura_cm: String(PERFIL_INICIAL.estatura_cm),
  actividad: PERFIL_INICIAL.actividad,
  objetivo: "min_costo",
  metaNutriente: "proteina",
  metaOperador: ">=",
  metaValor: "",
  metaBase: "absoluto",
  presupuesto: String(PRESUPUESTO_INICIAL),
  alergias: "",
  exclusiones: "",
  embarazo: false,
  lactancia: false,
  condicionesMedicas: "",
  metasExtra: [],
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
  const meta = trigger.metas?.[0];
  const objetivo =
    OBJETIVOS_FORMULARIO.find((item) => item.valor === trigger.objetivo.tipo) ??
    OBJETIVOS_FORMULARIO[0];
  const nutriente = objetivo.nutriente ?? meta?.nutriente ?? "proteina";
  return {
    edad: String(trigger.persona.edad),
    sexo: trigger.persona.sexo,
    peso_kg: String(trigger.persona.peso_kg),
    estatura_cm: String(trigger.persona.estatura_cm),
    actividad: trigger.persona.actividad,
    objetivo: trigger.objetivo.tipo,
    metaNutriente: nutriente,
    metaOperador: objetivo.operador ?? meta?.operador ?? ">=",
    metaValor: meta ? String(meta.valor) : "",
    metaBase:
      nutriente === "proteina" ? meta?.base ?? "absoluto" : "absoluto",
    presupuesto:
      trigger.presupuesto_semanal === null ||
      trigger.presupuesto_semanal === undefined
        ? ""
        : String(trigger.presupuesto_semanal),
    alergias: (trigger.alergias ?? []).join(", "),
    exclusiones: (trigger.exclusiones ?? []).join(", "),
    embarazo: Boolean(trigger.persona.embarazo),
    lactancia: Boolean(trigger.persona.lactancia),
    condicionesMedicas: (trigger.persona.condiciones_medicas ?? []).join(", "),
    metasExtra: (trigger.metas ?? []).slice(1),
  };
}

type ResultadoValidacion = {
  errores: Record<string, string>;
  trigger: Trigger | null;
};

function validarCampos(campos: Campos): ResultadoValidacion {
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
  const presupuestoTexto = campos.presupuesto.trim();
  const objetivoAdmiteSinPresupuesto =
    campos.objetivo === "min_costo" ||
    campos.objetivo === "min_carbohidrato" ||
    campos.objetivo === "min_grasa";
  let presupuesto: number | null = null;
  if (presupuestoTexto.length > 0) {
    presupuesto = Number(presupuestoTexto);
    if (!Number.isFinite(presupuesto) || presupuesto <= 0) {
      errores.presupuesto = "Ingresa un presupuesto semanal mayor a 0.";
    }
  } else if (!objetivoAdmiteSinPresupuesto) {
    errores.presupuesto = "Este objetivo requiere un presupuesto mayor a 0.";
  }

  const info = OBJETIVOS_FORMULARIO.find(
    (item) => item.valor === campos.objetivo
  );
  if (!info) {
    errores.objetivo = "Selecciona un objetivo de la lista.";
  }

  const metas: MetaTrigger[] = [];
  if (info) {
    const valorTexto = campos.metaValor.trim();
    const tieneValor = valorTexto.length > 0;
    if (info.nutriente) {
      if (tieneValor) {
        const valor = Number(valorTexto);
        if (!Number.isFinite(valor) || valor <= 0) {
          errores.metaValor = "La meta debe ser un numero mayor a 0.";
        } else {
          const base =
            info.nutriente === "proteina" ? campos.metaBase : "absoluto";
          metas.push({
            nutriente: info.nutriente,
            operador: info.operador ?? ">=",
            valor,
            base,
          });
        }
      }
    } else if (tieneValor) {
      const valor = Number(valorTexto);
      if (!campos.metaNutriente) {
        errores.metaNutriente = "Selecciona el nutriente de la meta.";
      }
      if (!Number.isFinite(valor) || valor <= 0) {
        errores.metaValor = "La meta debe ser un numero mayor a 0.";
      }
      if (!errores.metaNutriente && !errores.metaValor) {
        metas.push({
          nutriente: campos.metaNutriente,
          operador: campos.metaOperador,
          valor,
          base:
            campos.metaNutriente === "proteina" ? campos.metaBase : "absoluto",
        });
      }
    }
  }

  if (Object.keys(errores).length > 0) {
    return { errores, trigger: null };
  }

  if (info && !info.nutriente) {
    const nutrientePrimario = metas.length > 0 ? metas[0].nutriente : null;
    for (const extra of campos.metasExtra) {
      if (extra.nutriente !== nutrientePrimario) {
        metas.push(extra);
      }
    }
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
        embarazo: campos.embarazo,
        lactancia: campos.lactancia,
        condiciones_medicas: separarLista(campos.condicionesMedicas),
      },
      objetivo: { tipo: campos.objetivo },
      ...(metas.length > 0 ? { metas } : {}),
      presupuesto_semanal: presupuesto,
      alergias: separarLista(campos.alergias),
      exclusiones: separarLista(campos.exclusiones),
      dias: 7,
    },
  };
}

type Props = {
  onRevisar: (trigger: Trigger) => void;
  deshabilitado: boolean;
  triggerEdicion: Trigger | null;
  edicionId: number;
};

export default function MosaicoObjetivos({
  onRevisar,
  deshabilitado,
  triggerEdicion,
  edicionId,
}: Props) {
  const idBase = useId();
  const [abierto, setAbierto] = useState(false);
  const [campos, setCampos] = useState<Campos>(CAMPOS_INICIALES);
  const [errores, setErrores] = useState<Record<string, string>>({});
  const [intentoEnvio, setIntentoEnvio] = useState(false);

  useEffect(() => {
    if (edicionId > 0 && triggerEdicion) {
      setCampos(camposDesdeTrigger(triggerEdicion));
      setErrores({});
      setIntentoEnvio(false);
      setAbierto(true);
    }
  }, [edicionId, triggerEdicion]);

  const infoObjetivo = OBJETIVOS_FORMULARIO.find(
    (item) => item.valor === campos.objetivo
  );
  const nutrienteFijo = infoObjetivo?.nutriente ?? null;
  const operadorFijo = infoObjetivo?.operador ?? null;
  const baseDisponible =
    (nutrienteFijo ?? campos.metaNutriente) === "proteina";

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

  function cambiarObjetivo(valor: string) {
    const info = OBJETIVOS_FORMULARIO.find((item) => item.valor === valor);
    setCampos((previos) => ({
      ...previos,
      objetivo: valor,
      metaNutriente: info?.nutriente ?? "proteina",
      metaOperador: info?.operador ?? ">=",
      metaValor: "",
      metaBase: "absoluto",
      metasExtra: info?.nutriente ? [] : previos.metasExtra,
    }));
    setErrores({});
  }

  function enviarAvanzado(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    setIntentoEnvio(true);
    const resultado = validarCampos(campos);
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

  return (
    <section className="tarjeta" aria-label="Elegir objetivo del plan">
      <div className="seccion-encabezado">
        <p className="sobrelinea">Paso 1</p>
        <h2>Elige como optimizar tu canasta</h2>
        <p className="texto-s texto-suave">
          Cada tarjeta usa un perfil inicial editable (30 anos, 70 kg, 170 cm,
          actividad moderada, presupuesto S/ 150). Revisa los datos derivados
          antes de optimizar.
        </p>
      </div>

      <div className="mosaico">
        {OBJETIVOS_MOSAICO.map((objetivo) => (
          <button
            key={objetivo.tipo}
            type="button"
            className="tarjeta-objetivo"
            onClick={() => onRevisar(triggerDeMosaico(objetivo.tipo))}
            disabled={deshabilitado}
          >
            <span className="tarjeta-titulo">{objetivo.titulo}</span>
            <span className="tarjeta-descripcion">{objetivo.descripcion}</span>
            <span className="tarjeta-efecto">{objetivo.efecto}</span>
          </button>
        ))}
      </div>

      <details
        className="avanzado"
        open={abierto}
        onToggle={(evento) => setAbierto(evento.currentTarget.open)}
      >
        <summary>Opcion avanzada: formulario con los 8 objetivos</summary>
        <form
          className="formulario-rejilla"
          onSubmit={enviarAvanzado}
          noValidate
          aria-label="Formulario avanzado de datos y objetivo"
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

          <div className="campo">
            <label htmlFor={`${idBase}-objetivo`}>Objetivo</label>
            <select
              id={`${idBase}-objetivo`}
              name="objetivo"
              value={campos.objetivo}
              onChange={(evento) => cambiarObjetivo(evento.target.value)}
              aria-invalid={errores.objetivo ? true : undefined}
              aria-describedby={describirError("objetivo")}
              disabled={deshabilitado}
            >
              {OBJETIVOS_FORMULARIO.map((objetivo) => (
                <option key={objetivo.valor} value={objetivo.valor}>
                  {objetivo.etiqueta}
                </option>
              ))}
            </select>
            {mostrarError("objetivo")}
          </div>

          <div className="campo campo-ancho">
            <h3>Meta del objetivo (opcional)</h3>
            <p className="campo-ayuda">
              {nutrienteFijo
                ? `Meta sobre ${nutrienteFijo} con operador ${operadorFijo}. Deja el valor vacio para que el servidor derive la meta del requerimiento.`
                : "Agrega una meta con nutriente, operador y valor. Si dejas el valor vacio, el objetivo usa solo los requerimientos por defecto."}
            </p>
          </div>

          {!nutrienteFijo && (
            <div className="campo">
              <label htmlFor={`${idBase}-meta-nutriente`}>
                Nutriente de la meta
              </label>
              <select
                id={`${idBase}-meta-nutriente`}
                name="meta_nutriente"
                value={campos.metaNutriente}
                onChange={(evento) => {
                  const nutriente = evento.target.value;
                  setCampos((previos) => ({
                    ...previos,
                    metaNutriente: nutriente,
                    metaBase:
                      nutriente === "proteina" ? previos.metaBase : "absoluto",
                  }));
                }}
                aria-invalid={errores.metaNutriente ? true : undefined}
                aria-describedby={describirError("metaNutriente")}
                disabled={deshabilitado}
              >
                {NUTRIENTES_META.map((nutriente) => (
                  <option key={nutriente.valor} value={nutriente.valor}>
                    {nutriente.etiqueta}
                  </option>
                ))}
              </select>
              {mostrarError("metaNutriente")}
            </div>
          )}

          {!nutrienteFijo && (
            <div className="campo">
              <label htmlFor={`${idBase}-meta-operador`}>
                Operador de la meta
              </label>
              <select
                id={`${idBase}-meta-operador`}
                name="meta_operador"
                value={campos.metaOperador}
                onChange={(evento) =>
                  actualizar(
                    "metaOperador",
                    evento.target.value as ">=" | "<="
                  )
                }
                disabled={deshabilitado}
              >
                <option value=">=">Mayor o igual (&gt;=)</option>
                <option value="<=">Menor o igual (&lt;=)</option>
              </select>
            </div>
          )}

          <div className="campo">
            <label htmlFor={`${idBase}-meta-valor`}>Valor de la meta</label>
            <input
              id={`${idBase}-meta-valor`}
              name="meta_valor"
              type="number"
              inputMode="decimal"
              min={0}
              step={0.1}
              value={campos.metaValor}
              onChange={(evento) =>
                actualizar("metaValor", evento.target.value)
              }
              aria-invalid={errores.metaValor ? true : undefined}
              aria-describedby={describirError("metaValor")}
              disabled={deshabilitado}
            />
            {mostrarError("metaValor")}
          </div>

          {baseDisponible && (
            <div className="campo">
              <label htmlFor={`${idBase}-meta-base`}>Base de la meta</label>
              <select
                id={`${idBase}-meta-base`}
                name="meta_base"
                value={campos.metaBase}
                onChange={(evento) =>
                  actualizar(
                    "metaBase",
                    evento.target.value as MetaTrigger["base"]
                  )
                }
                disabled={deshabilitado}
              >
                <option value="absoluto">Absoluto (g/dia)</option>
                <option value="g_por_kg_peso">Por kg de peso (g/kg)</option>
              </select>
            </div>
          )}

          <div className="campo">
            <label htmlFor={`${idBase}-presupuesto`}>
              Presupuesto semanal (S/)
            </label>
            <input
              id={`${idBase}-presupuesto`}
              name="presupuesto"
              type="number"
              inputMode="decimal"
              min={1}
              step={0.5}
              value={campos.presupuesto}
              onChange={(evento) =>
                actualizar("presupuesto", evento.target.value)
              }
              aria-invalid={errores.presupuesto ? true : undefined}
              aria-describedby={describirError("presupuesto")}
              disabled={deshabilitado}
            />
            {mostrarError("presupuesto")}
          </div>

          <div className="campo">
            <label htmlFor={`${idBase}-embarazo`}>
              <input
                id={`${idBase}-embarazo`}
                name="embarazo"
                type="checkbox"
                checked={campos.embarazo}
                onChange={(evento) =>
                  actualizar("embarazo", evento.target.checked)
                }
                disabled={deshabilitado}
              />{" "}
              Embarazo
            </label>
          </div>

          <div className="campo">
            <label htmlFor={`${idBase}-lactancia`}>
              <input
                id={`${idBase}-lactancia`}
                name="lactancia"
                type="checkbox"
                checked={campos.lactancia}
                onChange={(evento) =>
                  actualizar("lactancia", evento.target.checked)
                }
                disabled={deshabilitado}
              />{" "}
              Lactancia
            </label>
          </div>

          <div className="campo campo-ancho">
            <label htmlFor={`${idBase}-condiciones`}>
              Condiciones medicas (separadas por coma)
            </label>
            <input
              id={`${idBase}-condiciones`}
              name="condiciones_medicas"
              type="text"
              value={campos.condicionesMedicas}
              onChange={(evento) =>
                actualizar("condicionesMedicas", evento.target.value)
              }
              placeholder="Ej. diabetes, hipertension"
              autoComplete="off"
              disabled={deshabilitado}
            />
          </div>

          {campos.metasExtra.length > 0 && (
            <div className="campo campo-ancho">
              <h3>Metas adicionales del trigger</h3>
              <ul className="chips">
                {campos.metasExtra.map((meta, indice) => (
                  <li
                    className="chip"
                    key={`extra-${meta.nutriente}-${indice}`}
                  >
                    {meta.nutriente} {meta.operador} {meta.valor}{" "}
                    {meta.base === "g_por_kg_peso" ? "g/kg" : "absoluto"}
                    <button
                      type="button"
                      onClick={() =>
                        setCampos((previos) => ({
                          ...previos,
                          metasExtra: previos.metasExtra.filter(
                            (_, posicion) => posicion !== indice
                          ),
                        }))
                      }
                      disabled={deshabilitado}
                    >
                      Quitar
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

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
            <button
              type="button"
              className="boton boton-secundario"
              onClick={() => {
                setCampos(CAMPOS_INICIALES);
                setErrores({});
                setIntentoEnvio(false);
              }}
              disabled={deshabilitado}
            >
              Restablecer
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
