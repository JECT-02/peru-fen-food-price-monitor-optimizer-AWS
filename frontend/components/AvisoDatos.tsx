export type FrescuraFuente = {
  fecha: string;
  edad_dias: number;
};

type Props = {
  edadDias?: number | null;
  frescura?: Record<string, FrescuraFuente>;
  texto?: string | null;
};

function textoDeEdad(edad: number): string {
  if (edad <= 0) {
    return "Precios actualizados el dia de hoy.";
  }
  if (edad === 1) {
    return "Precios de ayer. La ingesta se ejecuta a las 05:00 y 21:00 (hora de Lima).";
  }
  return `Precios de hace ${edad} dias. La ingesta se ejecuta a las 05:00 y 21:00 (hora de Lima).`;
}

export default function AvisoDatos({ edadDias, frescura, texto }: Props) {
  const entradas = Object.entries(frescura ?? {}).sort(([a], [b]) =>
    a.localeCompare(b, "es")
  );
  const mensaje = texto ?? (
    typeof edadDias === "number" ? textoDeEdad(edadDias) : null
  );
  const esAdvertencia = Boolean(
    texto || (typeof edadDias === "number" && edadDias >= 1)
  );

  if (!mensaje && entradas.length === 0) {
    return null;
  }

  return (
    <div
      className={`aviso${esAdvertencia ? " aviso-advertencia" : ""}`}
      role="status"
    >
      {mensaje && <p>{mensaje}</p>}
      {entradas.length > 0 && (
        <ul className="aviso-lista" aria-label="Frescura por fuente">
          {entradas.map(([fuente, dato]) => (
            <li key={fuente}>
              <strong>{fuente}</strong>{" "}
              {dato.edad_dias <= 0
                ? `actualizada hoy (${dato.fecha})`
                : dato.edad_dias === 1
                  ? `actualizada ayer (${dato.fecha})`
                  : `hace ${dato.edad_dias} dias (${dato.fecha})`}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
