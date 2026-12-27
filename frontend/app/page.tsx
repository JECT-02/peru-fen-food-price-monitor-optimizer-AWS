import type { Metadata } from "next";

import Dashboard from "./dashboard/page";

export const metadata: Metadata = {
  title: "Precios de la canasta",
};

export default function Inicio() {
  return <Dashboard />;
}
