const API = process.env.NEXT_PUBLIC_API_URL ?? "";

type Miembro = {
  edad: number;
  sexo: "varon" | "mujer";
  requerimientos_diarios: Record<string, number>;
};

type Canasta = {
  estado: string;
  costo_alimentos?: number;
  costo_total?: number;
  alimentos?: { nombre: string; gramos: number; costo: number }[];
  nutrientes?: Record<string, number>;
  menu?: unknown;
};

async function generarPlan(hogar: Miembro[], presupuesto: number) {
  const respuesta = await fetch(`${API}/planes`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      hogar,
      presupuesto,
      perfil: "balanceado",
      alergias: [],
      alimentos: [],
    }),
  });
  return respuesta.json();
}

export default function Planificador() {
  return (
    <main>
      <h1>Canasta semanal para tu hogar</h1>
      <p>
        Herramienta de orientacion, no consejo medico. No apta para embarazo,
        lactancia ni condiciones medicas.
      </p>
      <form
        onSubmit={async (evento) => {
          evento.preventDefault();
          const datos = new FormData(evento.currentTarget);
          const presupuesto = Number(datos.get("presupuesto"));
          const hogar: Miembro[] = [
            {
              edad: 35,
              sexo: "varon",
              requerimientos_diarios: {},
            },
          ];
          const canasta: Canasta = await generarPlan(hogar, presupuesto);
          console.log(canasta);
        }}
      >
        <label>
          Presupuesto semanal (S/)
          <input name="presupuesto" type="number" min={50} defaultValue={150} />
        </label>
        <button type="submit">Generar plan</button>
      </form>
    </main>
  );
}
