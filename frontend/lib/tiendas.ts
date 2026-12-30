const NOMBRES_TIENDA: Record<string, string> = {
  plazavea: "Plaza Vea",
  wong: "Wong",
  metro: "Metro",
  sisap: "MIDAGRI",
};

export function etiquetaTienda(fuente?: string | null): string {
  const valor = (fuente ?? "").trim();
  if (!valor) {
    return "Sin tienda";
  }
  return NOMBRES_TIENDA[valor.toLowerCase()] ?? valor;
}
