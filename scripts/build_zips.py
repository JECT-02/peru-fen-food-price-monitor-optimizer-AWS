import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIST = RAIZ / "dist"
PAQUETE = RAIZ / "build_pkg"
LIMITE_MB = 250

DEPENDENCIA = "httpx==0.29.0"
DEPENDENCIA_SOLVER = ["pulp==3.3.2", "highspy==1.11.0"]
PLATAFORMA_SOLVER = ["--platform", "manylinux2014_aarch64",
                     "--implementation", "cp", "--python-version", "3.12",
                     "--only-binary=:all:"]

MODULOS = {
    "scraper_vtex": {"handler": "scraper_vtex.py",
                     "modulos": ["catalogo.py", "vtex_core.py"],
                     "dependencias": [DEPENDENCIA], "plataforma": PLATAFORMA_SOLVER},
    "scraper_sisap": {"handler": "scraper_sisap.py",
                      "modulos": ["catalogo.py", "sisap_core.py"],
                      "dependencias": [DEPENDENCIA], "plataforma": PLATAFORMA_SOLVER},
    "silver": {"handler": "silver_lambda.py",
               "modulos": ["sisap_core.py", "entidades.py", "catalogo.py",
                           "presentaciones.py"],
               "datos": [("data/factores_conversion.json",
                          "data/factores_conversion.json")],
               "dependencias": ["polars==1.44.2"],
               "plataforma": PLATAFORMA_SOLVER},
    "dynamodb_loader": {"handler": "dynamodb_loader.py",
                        "modulos": [],
                        "dependencias": [],
                        "plataforma": PLATAFORMA_SOLVER},
    "planes": {"handler": "api_planes.py",
               "modulos": ["solver.py", "retrieval.py", "validador_menu.py",
                           "reparto_comidas.py", "cache_planes.py",
                           "validador_trigger.py",
                           "requerimientos.py", "quota.py", "guardrails.py",
                           "chat_intake.py", "prompts.py", "capacidades.py",
                           "cuentas.py"],
               "datos": [("data/recetario.json", "data/recetario.json"),
                         ("data/catalogo_nutricional.json",
                          "data/catalogo_nutricional.json"),
                         ("data/seguridad_config.json",
                          "data/seguridad_config.json"),
                         ("data/grupos_intercambio.json",
                          "data/grupos_intercambio.json"),
                         ("data/capacidades_optimizador.json",
                          "data/capacidades_optimizador.json"),
                         ("data/prompts.json", "data/prompts.json")],
               "dependencias": DEPENDENCIA_SOLVER,
               "plataforma": PLATAFORMA_SOLVER},
    "chat": {"handler": "chat_intake.py",
             "modulos": ["quota.py", "validador_trigger.py",
                         "requerimientos.py", "solver.py",
                         "guardrails.py", "prompts.py", "capacidades.py",
                         "cuentas.py"],
             "datos": [("data/catalogo_nutricional.json",
                        "data/catalogo_nutricional.json"),
                       ("data/seguridad_config.json",
                        "data/seguridad_config.json"),
                       ("data/capacidades_optimizador.json",
                        "data/capacidades_optimizador.json"),
                       ("data/prompts.json", "data/prompts.json")],
             "dependencias": DEPENDENCIA_SOLVER,
             "plataforma": PLATAFORMA_SOLVER},
    "catalogo_loader": {"handler": "catalogo_loader.py",
                        "modulos": [],
                        "datos": [("data/catalogo_nutricional.json",
                                   "data/catalogo_nutricional.json")],
                        "dependencias": [],
                        "plataforma": PLATAFORMA_SOLVER},
}


def tamaño_directorio(ruta: Path) -> int:
    return sum(archivo.stat().st_size for archivo in ruta.rglob("*") if archivo.is_file())


def construir(nombre: str, definicion: dict) -> None:
    if PAQUETE.exists():
        shutil.rmtree(PAQUETE)
    instalacion = [sys.executable, "-m", "pip", "install", "--quiet",
                   "--target", str(PAQUETE)] + definicion["dependencias"]
    if definicion["plataforma"]:
        instalacion += definicion["plataforma"]
    if len(definicion["dependencias"]):
        subprocess.run(instalacion, check=True)

    destino_src = PAQUETE / "src"
    destino_src.mkdir(parents=True, exist_ok=True)
    (destino_src / "__init__.py").write_text("", encoding="utf-8")
    for modulo in definicion["modulos"]:
        shutil.copy2(RAIZ / "src" / modulo, destino_src / modulo)
    for origen, destino in definicion.get("datos", []):
        destino_data = PAQUETE / Path(destino).parent
        destino_data.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ / origen, PAQUETE / destino)
    shutil.copy2(RAIZ / "src" / definicion["handler"], PAQUETE / definicion["handler"])

    tamaño_sin_comprimir = tamaño_directorio(PAQUETE)
    if tamaño_sin_comprimir > LIMITE_MB * 1024 * 1024:
        raise SystemExit(
            f"{nombre}: paquete sin comprimir {tamaño_sin_comprimir / 1024 / 1024:.1f} MB "
            f"excede el limite de {LIMITE_MB} MB"
        )
    DIST.mkdir(exist_ok=True)
    zip_destino = DIST / f"{nombre}.zip"
    if zip_destino.exists():
        zip_destino.unlink()
    with zipfile.ZipFile(zip_destino, "w", zipfile.ZIP_DEFLATED) as archivo:
        for archivo_interno in PAQUETE.rglob("*"):
            if archivo_interno.is_file():
                archivo.write(archivo_interno, archivo_interno.relative_to(PAQUETE))
    mb = zip_destino.stat().st_size / 1024 / 1024
    print(f"{nombre}.zip: {mb:.1f} MB comprimido | "
          f"{tamaño_sin_comprimir / 1024 / 1024:.1f} MB sin comprimir (limite {LIMITE_MB} MB)")


def main() -> None:
    for nombre, definicion in MODULOS.items():
        construir(nombre, definicion)


if __name__ == "__main__":
    main()
