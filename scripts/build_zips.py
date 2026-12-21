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
                     "dependencias": [DEPENDENCIA], "plataforma": None},
    "scraper_sisap": {"handler": "scraper_sisap.py",
                      "modulos": ["catalogo.py", "sisap_core.py"],
                      "dependencias": [DEPENDENCIA], "plataforma": None},
    "optimizador": {"handler": "optimizador_lambda.py",
                    "modulos": ["solver.py"],
                    "dependencias": DEPENDENCIA_SOLVER,
                    "plataforma": PLATAFORMA_SOLVER},
    "silver": {"handler": "silver_lambda.py",
               "modulos": [],
               "dependencias": ["polars==1.36.0"],
               "plataforma": PLATAFORMA_SOLVER},
    "dynamodb_loader": {"handler": "dynamodb_loader.py",
                        "modulos": [],
                        "dependencias": [],
                        "plataforma": None},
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
    subprocess.run(instalacion, check=True)

    destino_src = PAQUETE / "src"
    destino_src.mkdir(exist_ok=True)
    (destino_src / "__init__.py").write_text("", encoding="utf-8")
    for modulo in definicion["modulos"]:
        shutil.copy2(RAIZ / "src" / modulo, destino_src / modulo)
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
