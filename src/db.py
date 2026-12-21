import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def requerir(nombre: str) -> str:
    valor = os.getenv(nombre, "").strip()
    if not valor:
        raise RuntimeError(f"Variable de entorno requerida no definida: {nombre}")
    return valor


def cadena_conexion() -> str:
    import pyodbc

    partes = [
        f"DRIVER={{{requerir('DB_DRIVER')}}}",
        f"SERVER={requerir('DB_SERVER')}",
        f"DATABASE={requerir('DB_DATABASE')}",
        f"Encrypt={requerir('DB_ENCRYPT')}",
        f"TrustServerCertificate={requerir('DB_TRUST_CERT')}",
    ]
    if requerir("DB_TRUSTED_CONNECTION").lower() == "yes":
        partes.append("Trusted_Connection=yes")
    else:
        partes.append(f"UID={requerir('DB_USERNAME')}")
        partes.append(f"PWD={requerir('DB_PASSWORD')}")
    return ";".join(partes)


def conectar():
    import pyodbc

    return pyodbc.connect(cadena_conexion())
