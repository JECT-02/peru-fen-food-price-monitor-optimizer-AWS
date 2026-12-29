import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./css/tokens.css";
import "./css/global.css";

export const metadata: Metadata = {
  title: {
    default: "Canasta semanal",
    template: "%s | Canasta semanal",
  },
  description:
    "Planificador de canasta de alimentos y precios de Lima con orientacion nutricional.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <body>
        <a className="saltar" href="#contenido">
          Saltar al contenido
        </a>
        <header className="cabecera">
          <div className="contenedor cabecera-interior">
            <Link className="marca" href="/">
              Canasta semanal
            </Link>
            <nav aria-label="Navegacion principal">
              <ul className="nav-lista">
                <li>
                  <Link href="/">Precios</Link>
                </li>
                <li>
                  <Link href="/planificador">Planificador</Link>
                </li>
              </ul>
            </nav>
          </div>
        </header>
        {children}
        <footer className="pie">
          <div className="contenedor">
            <p>
              Herramienta de orientacion, no consejo medico. No apta para
              embarazo, lactancia ni condiciones medicas.
            </p>
            <p>
              Tu nombre, apellido y conversacion no se guardan en el servidor.
              Solo se guarda un identificador anonimo en el navegador para
              limitar el uso.
            </p>
            <p>
              Version 1.0. Autores: CRUZ TAIRO, JHON EDMILSON. Todos los
              derechos reservados.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
