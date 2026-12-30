import json
import time
import unittest
from pathlib import Path

from src.requerimientos import requerimientos_persona
from src.solver import NUTRIENTES, resolver

RAIZ = Path(__file__).resolve().parents[1]
CATALOGO = json.loads((RAIZ / "data" / "catalogo_nutricional.json")
                      .read_text(encoding="utf-8"))

PERSONA = {"edad": 30, "sexo": "varon", "peso_kg": 70.0,
           "estatura_cm": 170.0, "actividad": "moderado"}
GRUPOS_PROTEINA = ("Carnes y pescados", "Lacteos y huevos", "Legumbres")
GRUPOS_VERDURA = ("Hortalizas",)
SIN_COMPOSICION = {"Espinaca", "Pescado bonito", "Leche evaporada"}


def alimentos_sinteticos() -> list:
    alimentos = []
    for entrada in CATALOGO["alimentos"]:
        if any(entrada["nutrientes"].get(n) is None for n in NUTRIENTES):
            continue
        precio_kg = 2.0 + entrada["id"] * 0.25
        alimentos.append({
            "id": entrada["id"],
            "nombre": entrada["nombre"],
            "grupo": entrada["grupo"],
            "precio_por_gramo": round(precio_kg / 1000.0, 5),
            "desperdicio": float(entrada.get("desperdicio") or 0.0),
            "m_gramos": float(entrada.get("porcion_minima_g") or 50.0),
            "M_gramos": float(entrada.get("porcion_maxima_g") or 3500.0),
            "nutrientes": entrada["nutrientes"],
        })
    return alimentos


class PruebasCatalogoReal(unittest.TestCase):
    def setUp(self):
        self.alimentos = alimentos_sinteticos()
        self.requerimientos = {
            n: round(v * 7, 2)
            for n, v in requerimientos_persona(PERSONA).items()}

    def test_catalogo_tiene_73_alimentos_y_desperdicio_real(self):
        self.assertEqual(len(CATALOGO["alimentos"]), 73)
        con_desperdicio = [a for a in CATALOGO["alimentos"]
                           if (a.get("desperdicio") or 0) > 0]
        self.assertEqual(len(con_desperdicio), 24)

    def test_excluidos_por_composicion_son_los_esperados(self):
        nombres = {a["nombre"] for a in CATALOGO["alimentos"]
                   if any(a["nutrientes"].get(n) is None for n in NUTRIENTES)}
        self.assertEqual(nombres, SIN_COMPOSICION)
        por_nombre = {a["nombre"]: a for a in CATALOGO["alimentos"]}
        self.assertNotIn("Pavo", por_nombre)
        self.assertIn("Pechuga de pavo", por_nombre)
        self.assertEqual(
            por_nombre["Huevos"]["nutrientes"]["carbohidrato"], 2.9)
        self.assertIsNotNone(
            por_nombre["Huevos"]["nutrientes"]["vitamina_c"])

    def test_min_costo_cubre_banda_baja_con_datos_reales(self):
        inicio = time.perf_counter()
        solucion = resolver(
            self.alimentos, self.requerimientos, "balanceado",
            margen_abarrote=10.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA)
        self.assertLess(time.perf_counter() - inicio, 5.0)
        self.assertEqual(solucion["estado"], "optimo")
        for nutriente in NUTRIENTES:
            self.assertGreaterEqual(
                solucion["nutrientes"][nutriente],
                0.9 * self.requerimientos[nutriente] - 1e-6, nutriente)

    def test_meta_kcal_con_deficit_valido_resuelve(self):
        req = self.requerimientos
        pisos = {
            "kcal": 0.8 * req["kcal"],
            "carbohidrato": 130.0 * 7,
            "grasa": 0.2 * req["kcal"] / 9.0,
        }
        for objetivo_kcal in (15050.0, 0.8 * req["kcal"]):
            with self.subTest(objetivo_kcal=objetivo_kcal):
                solucion = resolver(
                    self.alimentos, req, "balanceado",
                    margen_abarrote=10.0,
                    grupos_proteina=GRUPOS_PROTEINA,
                    grupos_verdura=GRUPOS_VERDURA,
                    objetivo="min_costo",
                    metas={"kcal": ("<=", objetivo_kcal)},
                    pisos_minimos=pisos, techos={})
                self.assertEqual(solucion["estado"], "optimo")
                self.assertLessEqual(
                    solucion["nutrientes"]["kcal"], objetivo_kcal + 1e-3)
                self.assertGreaterEqual(
                    solucion["nutrientes"]["kcal"],
                    0.8 * req["kcal"] - 1e-3)

    def test_bandas_seguras_y_ranuras_son_factibles_para_menores(self):
        from src.api_planes import derivar_pisos_y_techos
        from src.cache_planes import (
            banda_segura,
            bucket_requerimiento,
            paso_requerimiento,
        )
        from src.requerimientos import cargar_configuracion
        from src.solver import (
            _escalar_ranuras,
            cargar_ranuras,
            ranuras_del_catalogo,
        )
        from pathlib import Path

        ranuras_base = cargar_ranuras(
            Path(__file__).resolve().parents[1]
            / "data" / "grupos_intercambio.json")
        perfiles = (
            {"edad": 4, "sexo": "varon", "peso_kg": 16.0,
             "estatura_cm": 103.0, "actividad": "ligero"},
            {"edad": 3, "sexo": "varon", "peso_kg": 12.5,
             "estatura_cm": 95.0, "actividad": "ligero"},
            {"edad": 4, "sexo": "mujer", "peso_kg": 15.0,
             "estatura_cm": 100.0, "actividad": "ligero"},
            {"edad": 5, "sexo": "mujer", "peso_kg": 17.5,
             "estatura_cm": 110.0, "actividad": "ligero"},
            {"edad": 7, "sexo": "varon", "peso_kg": 25.0,
             "estatura_cm": 122.0, "actividad": "ligero"},
        )
        for persona in perfiles:
            diarios = requerimientos_persona(persona)
            for dias in (1, 7, 14):
                with self.subTest(edad=persona["edad"], dias=dias):
                    semanales = {n: round(v * dias, 2)
                                 for n, v in diarios.items()}
                    req_dia_bucket = {
                        n: bucket_requerimiento(v / dias)
                        for n, v in semanales.items()}
                    req_bucket = {
                        n: round(req_dia_bucket[n] * dias, 2)
                        for n in semanales}
                    bandas = {
                        n: banda_segura(
                            req_bucket[n],
                            paso=paso_requerimiento(v / dias) * dias)
                        for n, v in semanales.items()}
                    holgura = paso_requerimiento(
                        diarios["proteina"]) / 2.0
                    pisos, techos = derivar_pisos_y_techos(
                        req_dia_bucket, cargar_configuracion(), dias,
                        holgura_proteina_g_dia=holgura)
                    ranuras, _ = ranuras_del_catalogo(
                        ranuras_base, self.alimentos)
                    solucion = resolver(
                        self.alimentos, req_bucket, "balanceado",
                        margen_abarrote=10.0 * dias / 7,
                        grupos_proteina=GRUPOS_PROTEINA,
                        grupos_verdura=GRUPOS_VERDURA,
                        objetivo="min_costo", pisos_minimos=pisos,
                        techos=techos, bandas_seguras=bandas,
                        escala_hogar=dias / 7, ranuras=ranuras)
                    self.assertEqual(solucion["estado"], "optimo")
                    esperadas = _escalar_ranuras(
                        ranuras, req_bucket, dias / 7, self.alimentos)
                    for ranura, escala in zip(ranuras, esperadas):
                        suma = sum(a["gramos"] for a in solucion["alimentos"]
                                   if a["id"] in ranura["ids"])
                        horizonte = dias / 7.0
                        self.assertGreaterEqual(
                            suma, escala["min_g_semana"] * horizonte - 0.2,
                            ranura["ranura"])
                        self.assertLessEqual(
                            suma, escala["max_g_semana"] * horizonte + 0.2,
                            ranura["ranura"])
                    for nutriente, valor in solucion["nutrientes"].items():
                        requerido = diarios[nutriente] * dias
                        self.assertGreaterEqual(
                            valor, 0.9 * requerido - 0.02, nutriente)
                        self.assertLessEqual(
                            valor, 1.1 * requerido + 0.02, nutriente)

    def test_bandas_seguras_no_se_descartan_por_infactibilidad(self):
        persona = {"edad": 4, "sexo": "varon", "peso_kg": 16.0,
                   "estatura_cm": 103.0, "actividad": "ligero"}
        diarios = requerimientos_persona(persona)
        semanales = {n: round(v * 7, 2) for n, v in diarios.items()}
        base = resolver(
            self.alimentos, semanales, "balanceado", margen_abarrote=10.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA)
        self.assertEqual(base["estado"], "optimo")
        infactible = resolver(
            self.alimentos, semanales, "balanceado", margen_abarrote=10.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            bandas_seguras={"proteina": (100000.0, 100000.0)})
        self.assertEqual(infactible["estado"], "infactible")

    def test_mujer_baja_en_energia_conserva_ranuras(self):
        from src.api_planes import derivar_pisos_y_techos
        from src.cache_planes import (
            banda_segura,
            bucket_requerimiento,
            paso_requerimiento,
        )
        from src.requerimientos import cargar_configuracion
        from src.solver import cargar_ranuras, ranuras_del_catalogo

        persona = {"edad": 30, "sexo": "mujer", "peso_kg": 55.0,
                   "estatura_cm": 155.0, "actividad": "sedentario"}
        diarios = requerimientos_persona(persona)
        semanales = {n: round(v * 7, 2) for n, v in diarios.items()}
        req_dia_bucket = {
            n: bucket_requerimiento(v / 7) for n, v in semanales.items()}
        req_bucket = {n: round(req_dia_bucket[n] * 7, 2)
                      for n in semanales}
        bandas = {
            n: banda_segura(req_bucket[n],
                            paso=paso_requerimiento(v / 7) * 7)
            for n, v in semanales.items()}
        config = cargar_configuracion()
        pisos, techos = derivar_pisos_y_techos(req_dia_bucket, config, 7)
        ranuras, _ = ranuras_del_catalogo(
            cargar_ranuras(RAIZ / "data" / "grupos_intercambio.json"),
            self.alimentos)
        solucion = resolver(
            self.alimentos, req_bucket, "balanceado",
            margen_abarrote=10.0, grupos_proteina=GRUPOS_PROTEINA,
            grupos_verdura=GRUPOS_VERDURA, objetivo="min_costo",
            pisos_minimos=pisos, techos=techos, bandas_seguras=bandas,
            ranuras=ranuras)
        self.assertEqual(solucion["estado"], "optimo")
        referencia = config["kcal_referencia_ranuras"] * 7.0
        factor = min(1.0, req_bucket["kcal"] / referencia)
        self.assertLess(factor, 1.0)
        for ranura in ranuras:
            suma = sum(a["gramos"] for a in solucion["alimentos"]
                       if a["id"] in ranura["ids"])
            self.assertGreaterEqual(
                suma, ranura["min_g_semana"] * factor - 0.2,
                ranura["ranura"])

    def test_max_proteina_supera_min_costo_con_datos_reales(self):
        minimo = resolver(
            self.alimentos, self.requerimientos, "balanceado",
            margen_abarrote=10.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA)
        presupuesto = round(minimo["costo_alimentos"] * 1.5, 2)
        maximo = resolver(
            self.alimentos, self.requerimientos, "balanceado",
            margen_abarrote=10.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            objetivo="max_proteina",
            metas={"proteina": (">=", self.requerimientos["proteina"])},
            presupuesto=presupuesto)
        self.assertEqual(maximo["estado"], "optimo")
        self.assertGreater(maximo["nutrientes"]["proteina"],
                           minimo["nutrientes"]["proteina"])
        self.assertLessEqual(maximo["costo_alimentos"], presupuesto + 0.05)

    def test_desperdicio_real_influye_en_la_compra(self):
        con_desperdicio = {a["nombre"]: a["desperdicio"]
                           for a in self.alimentos if a["desperdicio"] > 0}
        self.assertIn("Platano", con_desperdicio)
        self.assertGreater(con_desperdicio["Platano"], 0.3)

    def test_alternativas_mga_diversas_con_datos_reales(self):
        from src.solver import resolver_alternativas

        alternativas = resolver_alternativas(
            self.alimentos, self.requerimientos, "balanceado",
            margen_abarrote=10.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=3, delta=0.10)
        self.assertEqual(len(alternativas), 3)
        original = {a["id"]: a["gramos"]
                    for a in alternativas[0]["alimentos"]}
        for solucion in alternativas[1:]:
            otros = {a["id"]: a["gramos"] for a in solucion["alimentos"]}
            distintos = [i for i in original
                         if otros.get(i, 0.0) != original.get(i, 0.0)]
            self.assertGreater(len(distintos), 0)
            tope = round(alternativas[0]["costo_alimentos"] * 1.1, 2) + 0.01
            self.assertLessEqual(solucion["costo_alimentos"], tope)
            for nutriente, requerido in self.requerimientos.items():
                self.assertGreaterEqual(
                    solucion["nutrientes"][nutriente],
                    0.9 * requerido - 1e-6, nutriente)


if __name__ == "__main__":
    unittest.main()
