import os
from pathlib import Path

from dotenv import load_dotenv
import pyodbc

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def cadena_conexion() -> str:
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    server = os.getenv("DB_SERVER", "localhost")
    base = os.getenv("DB_DATABASE", "PRECIOS_CANASTA")
    partes = [
        f"DRIVER={{{driver}}}",
        f"SERVER={server}",
        f"DATABASE={base}",
        f"Encrypt={os.getenv('DB_ENCRYPT', 'yes')}",
        f"TrustServerCertificate={os.getenv('DB_TRUST_CERT', 'yes')}",
    ]
    if os.getenv("DB_TRUSTED_CONNECTION", "yes").lower() == "yes":
        partes.append("Trusted_Connection=yes")
    else:
        partes.append(f"UID={os.getenv('DB_USERNAME')}")
        partes.append(f"PWD={os.getenv('DB_PASSWORD')}")
    return ";".join(partes)


def conectar() -> pyodbc.Connection:
    return pyodbc.connect(cadena_conexion())
