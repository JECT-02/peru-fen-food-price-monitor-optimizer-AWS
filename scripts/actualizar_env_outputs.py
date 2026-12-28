import json
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ENV = RAIZ / ".env"
MAPA = {
    "api_endpoint": "NEXT_PUBLIC_API_URL",
    "frontend_domain": "FRONTEND_DOMAIN",
    "frontend_app": "FRONTEND_APP",
    "bronze_bucket": "BRONZE_BUCKET",
    "sns_topic_arn": "ALERTS_TOPIC_ARN",
    "param_root": "PARAM_ROOT",
    "guardrail_id": "GUARDRAIL_ID",
    "guardrail_version": "GUARDRAIL_VERSION",
    "lambda_vtex": "LAMBDA_VTEX",
    "lambda_sisap": "LAMBDA_SISAP",
}


def leer_env() -> tuple[dict, list]:
    valores = {}
    orden = []
    if ENV.exists():
        for linea in ENV.read_text(encoding="utf-8").splitlines():
            s = linea.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            if k not in valores:
                orden.append(k)
            valores[k] = v.strip()
    return valores, orden


def main() -> None:
    proceso = subprocess.run(
        ["terraform", "-chdir=infra", "output", "-json"],
        cwd=RAIZ, capture_output=True, text=True, check=True)
    salidas = json.loads(proceso.stdout)
    valores, orden = leer_env()
    for clave, variable in MAPA.items():
        if clave in salidas:
            valor = str(salidas[clave]["value"])
            if variable not in valores:
                orden.append(variable)
            valores[variable] = valor
    contenido = "\n".join(f"{k}={valores[k]}" for k in orden) + "\n"
    ENV.write_text(contenido, encoding="utf-8")
    print("Variables de Terraform actualizadas en .env")


if __name__ == "__main__":
    main()
