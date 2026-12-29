import unittest
from pathlib import Path

from src.solver import (
    cargar_ranuras,
    ranuras_del_catalogo,
    resolver_alternativas,
)
from tests.test_solver import (
    ALIMENTOS,
    GRUPOS_PROTEINA,
    GRUPOS_VERDURA,
    REQUERIMIENTOS_ADULTO,
)

RAIZ = Path(__file__).resolve().parents[1]
REQUERIMIENTO = dict(REQUERIMIENTOS_ADULTO)

RANURA_TUBERCULOS = {
    "ranura": "tuberculos",
    "min_g_semana": 500,
    "max_g_semana": 6000,
    "max_individual_g": 3000,
    "ids": [4],
}


def alimentos_con_tuberculo_extra():
    alimentos = [dict(a) for a in ALIMENTOS]
    alimentos.append({
        "id": 20, "nombre": "Yuca", "grupo": "Tuberculos y raices",
        "precio_por_gramo": 0.004, "desperdicio": 0.0,
        "m_gramos": 100, "M_gramos": 2500,
        "nutrientes": {"kcal": 160, "proteina": 1.4, "grasa": 0.3,
                       "carbohidrato": 38, "hierro": 0.7, "calcio": 30,
                       "vitamina_a": 0, "vitamina_c": 30},
    })
    return alimentos


class PruebasRanuras(unittest.TestCase):
    def test_carga_del_archivo_versionado(self):
        ranuras = cargar_ranuras(RAIZ / "data" / "grupos_intercambio.json")
        self.assertEqual(len(ranuras), 8)
        nombres = {r["ranura"] for r in ranuras}
        self.assertIn("tuberculos", nombres)
        self.assertIn("proteina_animal", nombres)
        self.assertEqual(ranuras[0]["estado"] if "estado" in ranuras[0]
                         else "propuesto", "propuesto")

    def test_ranuras_del_catalogo_resuelven_ids(self):
        datos = cargar_ranuras(RAIZ / "data" / "grupos_intercambio.json")
        alimentos = alimentos_con_tuberculo_extra()
        nombres = {a["nombre"] for a in alimentos}
        efectivas, sin_candidatos = ranuras_del_catalogo(datos, alimentos)
        for ranura in efectivas:
            for pid in ranura["ids"]:
                self.assertIn(pid, {a["id"] for a in alimentos})
        nombres_cubiertos = {a["nombre"] for a in alimentos
                             for r in efectivas
                             if a["id"] in r["ids"]}
        faltantes = [r["ranura"] for r in datos
                     if not (r["candidatos"] and set(r["candidatos"])
                             & nombres)]
        self.assertEqual(set(faltantes), set(sin_candidatos))

    def test_papa_excluida_llena_la_ranura_con_otro_tuberculo(self):
        alimentos = alimentos_con_tuberculo_extra()
        papa_ids = {a["id"] for a in alimentos
                    if "Papa" in a["nombre"]}
        ranura = dict(RANURA_TUBERCULOS)
        ranura["ids"] = [i for i in papa_ids if i != 4] + [20]
        solucion = resolver_alternativas(
            alimentos, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=1, delta=0.10, ranuras=[ranura])
        self.assertTrue(str(solucion[0]["estado"]).startswith("optimo"))
        tuberculos_en_canasta = [a for a in solucion[0]["alimentos"]
                                 if a["grupo"] == "Tuberculos y raices"]
        self.assertGreaterEqual(sum(a["gramos"] for a in tuberculos_en_canasta),
                                ranura["min_g_semana"] - 0.1)

    def test_max_individual_anti_monopolio(self):
        alimentos = alimentos_con_tuberculo_extra()
        papa_ids = {a["id"] for a in alimentos if "Papa" in a["nombre"]}
        ranura = dict(RANURA_TUBERCULOS)
        ranura["ids"] = list(papa_ids) + [20]
        ranura["max_individual_g"] = 800
        solucion = resolver_alternativas(
            alimentos, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=1, delta=0.10, ranuras=[ranura])
        self.assertTrue(str(solucion[0]["estado"]).startswith("optimo"))
        for a in solucion[0]["alimentos"]:
            if a["id"] in ranura["ids"]:
                self.assertLessEqual(a["gramos"], 800 + 1)

    def test_ranura_infactible_no_se_elimina_silenciosamente(self):
        ranura = dict(RANURA_TUBERCULOS)
        ranura["ids"] = [999]
        ranura["min_g_semana"] = 100
        ranura["max_g_semana"] = 200
        ranura["max_individual_g"] = 200
        solucion = resolver_alternativas(
            alimentos_con_tuberculo_extra(), REQUERIMIENTO, "balanceado",
            margen_abarrote=5.0, grupos_proteina=GRUPOS_PROTEINA,
            grupos_verdura=GRUPOS_VERDURA, K=1, delta=0.10,
            ranuras=[ranura])
        self.assertEqual(solucion[0]["estado"], "infactible")

    def test_ranura_sin_candidatos_disponibles(self):
        datos = [{
            "ranura": "frutos_del_mar",
            "min_g_semana": 500,
            "max_g_semana": 2000,
            "max_individual_g": 1000,
            "candidatos": ["Pescado jurel"],
        }]
        efectivas, sin_candidatos = ranuras_del_catalogo(
            datos, alimentos_con_tuberculo_extra())
        self.assertEqual(sin_candidatos, ["frutos_del_mar"])
        self.assertEqual(efectivas, [])

    def test_tope_de_un_alimento_y_minimo_practico_por_ranura(self):
        alimentos = alimentos_con_tuberculo_extra()
        papa_ids = {a["id"] for a in alimentos if "Papa" in a["nombre"]}
        ranura = dict(RANURA_TUBERCULOS)
        ranura["ids"] = list(papa_ids) + [20]
        ranura["max_distintos"] = 1
        ranura["min_individual_g_semana"] = 200
        ranura["max_individual_g"] = 3000
        solucion = resolver_alternativas(
            alimentos, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=1, delta=0.10, ranuras=[ranura])[0]
        self.assertTrue(str(solucion["estado"]).startswith("optimo"))
        elegidos = [
            a for a in solucion["alimentos"]
            if a["id"] in ranura["ids"] and a["gramos"] > 0
        ]
        self.assertEqual(len(elegidos), 1)
        self.assertGreaterEqual(elegidos[0]["gramos"], 200 - 0.1)

    def test_mga_respeta_las_ranuras(self):
        alimentos = alimentos_con_tuberculo_extra()
        papa_ids = {a["id"] for a in alimentos if "Papa" in a["nombre"]}
        ranura = dict(RANURA_TUBERCULOS)
        ranura["ids"] = list(papa_ids) + [20]
        alternativas = resolver_alternativas(
            alimentos, REQUERIMIENTO, "balanceado", margen_abarrote=5.0,
            grupos_proteina=GRUPOS_PROTEINA, grupos_verdura=GRUPOS_VERDURA,
            K=2, delta=0.10, ranuras=[ranura])
        self.assertEqual(len(alternativas), 2)
        for solucion in alternativas:
            suma = sum(a["gramos"] for a in solucion["alimentos"]
                       if a["id"] in ranura["ids"])
            self.assertGreaterEqual(suma, ranura["min_g_semana"])
            self.assertLessEqual(suma, ranura["max_g_semana"])


if __name__ == "__main__":
    unittest.main()
