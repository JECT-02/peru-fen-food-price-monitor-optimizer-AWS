"use client";

import { useId } from "react";

import type { Revision, Trigger } from "./Chat";

const ACTIVIDADES: Record<string, string> = {
  sedentario: "Sedentario",
  ligero: "Ligero",
  moderado: "Moderado",
  alto: "Alto",
};

const SEXOS: Record<string, string> = {
  varon: "Varon",
  mujer: "Mujer",
};

const OBJETIVOS: Record<string, string> = {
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

const NUTRIENTES: Record<string, { etiqueta: string; unidad: string }> = {
  kcal: { etiqueta: "Energia", unidad: "kcal/dia" },
  proteina: { etiqueta: "Proteina", unidad: "g/dia" },
  grasa: { etiqueta: "Grasa", unidad: "g/dia" },
  carbohidrato: { etiqueta: "Carbohidrato", unidad: "g/dia" },
  hierro: { etiqueta: "Hierro", unidad: "mg/dia" },
  calcio: { etiqueta: "Calcio", unidad: "mg/dia" },
  vitamina_a: { etiqueta: "Vitamina A", unidad: "mcg/dia" },
  vitamina_c: { etiqueta: "Vitamina C", unidad: "mg/dia" },
};

function numero(valor: number, decimales = 1): string {
  return valor.toLocaleString("es-PE", {
    minimumFractionDigits: 0,
    maximumFractionDigits: decimales,
  });
}

type Props = {
  trigger: Trigger;
  revision: Revision;
  nota: string;
  preferenciaChat?: string;
  onNota: (valor: string) => void;
  onConfirmar: () => void;
  onVolver: () => void;
  enviando: boolean;
  error: string | null;
};

export default function Confirmacion({
  trigger,
  revision,
  nota,
  preferenciaChat = "",
  onNota,
  onConfirmar,
  onVolver,
  enviando,
  error,
}: Props) {
  const idBase = useId();
  const tituloId = `${idBase}-titulo`;
  const notaId = `${idBase}-nota`;
  const notaAyudaId = `${idBase}-nota-ayuda`;
  const persona = revision.persona ?? trigger.persona;
  const objetivo = revision.objetivo ?? trigger.objetivo.tipo;
  const objetivos = revision.objetivos
    ?? trigger.objetivo.tipos
    ?? [objetivo];
  const requerimientos = revision.requerimientos ?? {};
  const metas = Object.entries(revision.metas ?? {});
  const clamps = revision.clamps ?? [];
  const alergias = revision.alergias ?? trigger.alergias ?? [];
  const exclusiones = revision.exclusiones ?? trigger.exclusiones ?? [];
  const dias = revision.dias ?? trigger.dias;

  return (
    <section className="tarjeta" aria-labelledby={tituloId}>
      <div className="seccion-encabezado">
        <p className="sobrelinea">Paso previo al calculo</p>
        <h2 id={tituloId}>Confirma tus datos</h2>
        <p className="texto-s texto-suave">
          El servidor derivo estos requerimientos y metas con las formulas
          configuradas. Puedes ajustar las indicaciones del menu antes de
          optimizar.
        </p>
      </div>

      <dl className="datos-lista">
        <div className="dato">
          <dt>Edad</dt>
          <dd>{persona.edad} anos</dd>
        </div>
        <div className="dato">
          <dt>Sexo</dt>
          <dd>{SEXOS[persona.sexo] ?? persona.sexo}</dd>
        </div>
        <div className="dato">
          <dt>Peso</dt>
          <dd>{numero(persona.peso_kg, 1)} kg</dd>
        </div>
        <div className="dato">
          <dt>Estatura</dt>
          <dd>{numero(persona.estatura_cm, 1)} cm</dd>
        </div>
        <div className="dato">
          <dt>Actividad</dt>
          <dd>{ACTIVIDADES[persona.actividad] ?? persona.actividad}</dd>
        </div>
        <div className="dato">
          <dt>Objetivos</dt>
          <dd>
            {objetivos.map((item) => OBJETIVOS[item] ?? item).join(" + ")}
          </dd>
        </div>
        {typeof dias === "number" && (
          <div className="dato">
            <dt>Horizonte</dt>
            <dd>{dias} dias</dd>
          </div>
        )}
      </dl>

      {(alergias.length > 0 || exclusiones.length > 0) && (
        <div className="seccion-encabezado">
          <h3>Restricciones declaradas</h3>
          <ul className="chips">
            {alergias.map((alergia) => (
              <li className="chip" key={`alergia-${alergia}`}>
                <strong>Alergia</strong> {alergia}
              </li>
            ))}
            {exclusiones.map((exclusion) => (
              <li className="chip" key={`exclusion-${exclusion}`}>
                <strong>Exclusion</strong> {exclusion}
              </li>
            ))}
          </ul>
        </div>
      )}

      {metas.length > 0 && (
        <div className="seccion-encabezado">
          <h3>Metas del objetivo</h3>
          <p className="texto-s texto-suave">
            Restricciones duras que el optimizador aplicara al calcular la
            canasta.
          </p>
          <ul className="lista-simple">
            {metas.map(([clave, meta]) => {
              const dato = NUTRIENTES[clave];
              const unidad = dato ? dato.unidad : "unidad/dia";
              const etiqueta = dato ? dato.etiqueta : clave;
              return (
                <li key={clave}>
                  {etiqueta} {meta.operador} {numero(meta.valor_dia, 1)}{" "}
                  {unidad}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <div className="seccion-encabezado">
        <h3>Requerimientos diarios base</h3>
        <p className="texto-s texto-suave">
          Valores de referencia de las formulas (por ejemplo, la proteina base
          es 0.8 g/kg). Si un nutriente tiene una meta del objetivo, el
          optimizador exige esa meta y no solo este valor base.
        </p>
        {Object.keys(requerimientos).length === 0 ? (
          <p className="texto-s texto-suave">
            El servidor no devolvio requerimientos para esta revision.
          </p>
        ) : (
          <dl className="datos-lista">
            {Object.entries(NUTRIENTES).map(([clave, { etiqueta, unidad }]) => {
              const valor = requerimientos[clave];
              if (valor === undefined) {
                return null;
              }
              const meta = metas.find(([claveMeta]) => claveMeta === clave)?.[1];
              return (
                <div className="dato" key={clave}>
                  <dt>{meta ? `${etiqueta} (base)` : etiqueta}</dt>
                  <dd>
                    {clave === "kcal"
                      ? `${numero(valor * 0.9, 0)} a ${numero(
                          valor * 1.1,
                          0
                        )} ${unidad} (banda 90-110 %)`
                      : `${numero(valor, 1)} ${unidad}`}
                    {meta && (
                      <>
                        {" · meta "}
                        {meta.operador} {numero(meta.valor_dia, 1)} {unidad}
                      </>
                    )}
                  </dd>
                </div>
              );
            })}
          </dl>
        )}
      </div>

      {clamps.length > 0 && (
        <div className="aviso aviso-advertencia" role="status">
          <p>Ajustes del validador:</p>
          <ul className="lista-simple">
            {clamps.map((ajuste) => (
              <li key={ajuste}>{ajuste}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="campo">
        <label htmlFor={notaId}>Indicaciones para el menu (opcional)</label>
        <textarea
          id={notaId}
          value={nota}
          onChange={(evento) => onNota(evento.target.value)}
          maxLength={500}
          aria-describedby={notaAyudaId}
          placeholder="Ej. lo mas simple posible, rapidisimo de cocinar"
          disabled={enviando}
        />
        <p id={notaAyudaId} className="campo-ayuda">
          {nota.length} de 500 caracteres. Se envia al redactor del menu como
          preferencia y el validador revisa que respete la canasta.
        </p>
        {preferenciaChat.trim() && (
          <p className="texto-s texto-suave">
            Preferencia de la conversacion: {preferenciaChat.trim()}
          </p>
        )}
      </div>

      {error && (
        <div className="aviso aviso-error" role="alert">
          <p>{error}</p>
        </div>
      )}

      <div className="acciones">
        <button
          type="button"
          className="boton boton-primario"
          onClick={onConfirmar}
          disabled={enviando}
        >
          {enviando ? "Optimizando..." : "Optimizar"}
        </button>
        <button
          type="button"
          className="boton boton-secundario"
          onClick={onVolver}
          disabled={enviando}
        >
          Volver
        </button>
        {enviando && (
          <p className="texto-s texto-suave" role="status" aria-live="polite">
            Calculando la canasta y redactando el menu...
          </p>
        )}
      </div>
    </section>
  );
}
