import argparse
import os
import sys
from pathlib import Path

import boto3

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src.cuentas import eliminar_cuenta


def _cliente_cognito(region: str):
    return boto3.client("cognito-idp", region_name=region)


def crear_cuenta(usuario_pool: str, tabla: str, email: str, password: str,
                 region: str) -> dict:
    cliente = _cliente_cognito(region)
    cliente.admin_create_user(
        UserPoolId=usuario_pool,
        Username=email,
        UserAttributes=[
            {"Name": "email", "Value": email},
            {"Name": "email_verified", "Value": "true"},
        ],
        MessageAction="SUPPRESS",
    )
    cliente.admin_set_user_password(
        UserPoolId=usuario_pool,
        Username=email,
        Password=password,
        Permanent=True,
    )
    usuario = cliente.admin_get_user(
        UserPoolId=usuario_pool, Username=email)
    atributos = {
        a["Name"]: a["Value"] for a in usuario.get("UserAttributes", [])
    }
    return {"usuario": email, "sub": atributos.get("sub"),
            "tabla": tabla}


def eliminar_por_email(usuario_pool: str, tabla: str, email: str,
                       region: str) -> dict:
    cliente = _cliente_cognito(region)
    usuario = cliente.admin_get_user(
        UserPoolId=usuario_pool, Username=email)
    atributos = {a["Name"]: a["Value"] for a in usuario.get("UserAttributes", [])}
    sub = atributos.get("sub") or usuario.get("Username")
    recursos = boto3.resource("dynamodb", region_name=region)
    eliminados = eliminar_cuenta(recursos.Table(tabla), sub)
    cliente.admin_delete_user(UserPoolId=usuario_pool, Username=email)
    return {"usuario": email, "sub": sub, "planes_eliminados": eliminados}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("accion", choices=("crear", "eliminar"))
    parser.add_argument("--email", required=True)
    parser.add_argument("--password")
    parser.add_argument("--user-pool-id",
                        default=os.environ.get("COGNITO_USER_POOL_ID", ""))
    parser.add_argument("--table",
                        default=os.environ.get("DYNAMODB_TABLE", ""))
    parser.add_argument("--region", default=os.environ.get("AWS_REGION",
                                                           "us-east-1"))
    argumentos = parser.parse_args()
    if not argumentos.user_pool_id or not argumentos.table:
        parser.error("indica --user-pool-id y --table o define las variables")
    if argumentos.accion == "crear":
        if not argumentos.password:
            parser.error("crear requiere --password")
        resultado = crear_cuenta(
            argumentos.user_pool_id, argumentos.table, argumentos.email,
            argumentos.password, argumentos.region)
    else:
        resultado = eliminar_por_email(
            argumentos.user_pool_id, argumentos.table, argumentos.email,
            argumentos.region)
    print(resultado)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
