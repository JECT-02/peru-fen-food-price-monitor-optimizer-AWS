import ast
import importlib.util
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def cargar_build_zips():
    ruta = RAIZ / "scripts" / "build_zips.py"
    especificacion = importlib.util.spec_from_file_location("build_zips", ruta)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


def modulos_importados(archivo: Path) -> set:
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))
    importados = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ImportFrom) and nodo.module:
            if nodo.module.startswith("src."):
                importados.add(nodo.module.split(".", 1)[1] + ".py")
    return importados


class PruebasBuildZips(unittest.TestCase):
    def test_modulos_cubren_dependencias_de_los_handlers(self):
        build_zips = cargar_build_zips()
        for nombre, definicion in build_zips.MODULOS.items():
            incluidos = set(definicion["modulos"])
            pendientes = [definicion["handler"]]
            necesarios = set()
            visitados = set()
            while pendientes:
                archivo = pendientes.pop()
                if archivo in visitados:
                    continue
                visitados.add(archivo)
                for importado in modulos_importados(RAIZ / "src" / archivo):
                    necesarios.add(importado)
                    if importado in incluidos and importado not in visitados:
                        pendientes.append(importado)
            self.assertTrue(
                necesarios <= incluidos,
                f"{nombre}: faltan {sorted(necesarios - incluidos)}",
            )
            for archivo in incluidos | {definicion["handler"]}:
                self.assertTrue((RAIZ / "src" / archivo).is_file(),
                                f"{nombre}: no existe src/{archivo}")

    def test_todos_los_paquetes_pinean_plataforma(self):
        build_zips = cargar_build_zips()
        for nombre, definicion in build_zips.MODULOS.items():
            self.assertTrue(definicion.get("plataforma"), nombre)

    def test_paquetes_con_solver_incluyen_pulp_y_highspy(self):
        build_zips = cargar_build_zips()
        for nombre, definicion in build_zips.MODULOS.items():
            usa_solver = (
                "solver.py" in definicion["modulos"]
                or definicion["handler"] == "solver.py"
            )
            if not usa_solver:
                continue
            self.assertIn("pulp==3.3.2", definicion["dependencias"], nombre)
            self.assertIn("highspy==1.11.0", definicion["dependencias"], nombre)
            self.assertTrue(definicion["plataforma"], nombre)


if __name__ == "__main__":
    unittest.main()
