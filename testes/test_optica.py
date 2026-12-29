import unittest
from dataclasses import replace
from datetime import date

from rastro.optica import Amostra, Cena, comparar, nbr


class TestOptica(unittest.TestCase):
    def setUp(self):
        self.a = Cena(
            "exemplo-a",
            "S2_L2A",
            date(2025, 8, 1),
            32721,
            500000,
            9500000,
            2,
            1,
            20,
            "B8A",
            "B12",
        )
        self.b = replace(self.a, identificador="exemplo-b", data=date(2025, 8, 20))
        self.x = Amostra(0.6, 0.2, 4)
        self.y = Amostra(0.2, 0.6, 5)

    def test_ordem_e_intersecao_de_mascaras(self):
        r = comparar(
            self.a, self.b, [self.x, self.y], [self.y, replace(self.x, qualidade=8)]
        )
        self.assertEqual(r["pares_validos"], 1)
        self.assertAlmostEqual(r["dnbr"][0], 1.0)
        self.assertIsNone(r["dnbr"][1])
        self.assertEqual(r["fracao_valida"], 0.5)
        self.assertAlmostEqual(r["mediana_dnbr"], 1.0)

    def test_mudanca_negativa_e_zero(self):
        r = comparar(self.a, self.b, [self.y, self.y], [self.x, self.y])
        self.assertAlmostEqual(r["dnbr"][0], -1.0)
        self.assertEqual(r["dnbr"][1], 0.0)

    def test_sem_par_valido(self):
        for q in [0, 1, 2, 3, 6, 7, 8, 9, 10, 11, True, None]:
            a = replace(self.x, qualidade=q)
            r = comparar(self.a, self.b, [a, self.x], [self.y, a])
            self.assertIsNone(r["mediana_dnbr"])
            self.assertEqual(r["fracao_valida"], 0)

    def test_recusa_dn_nodata_e_divisao_por_zero(self):
        for v in [None, 9999, -0.1, True, float("nan"), float("inf")]:
            self.assertIsNone(nbr("S2_L2A", Amostra(v, 0.5, 4)))
        self.assertIsNone(nbr("S2_L2A", Amostra(0, 0, 4)))

    def test_landsat_quality(self):
        for produto in ("L8_C2_L2", "L9_C2_L2"):
            ok = Amostra(0.6, 0.2, 21824, 0)
            self.assertAlmostEqual(nbr(produto, ok), 0.5)
            for bit in (0, 1, 2, 3, 4, 5, 7, 9, 11, 13, 15):
                self.assertIsNone(nbr(produto, replace(ok, qualidade=64 | (1 << bit))))
            for sat in (None, True, 16, 64, 2048):
                self.assertIsNone(nbr(produto, replace(ok, saturacao=sat)))

    def test_metadados(self):
        for alteracao in [
            dict(nir="B08"),
            dict(epsg=4326),
            dict(resolucao_m=10),
            dict(x0=float("inf")),
            dict(altura=0),
            dict(identificador=" "),
        ]:
            with self.assertRaises(ValueError):
                replace(self.a, **alteracao)

    def test_pares_incompativeis(self):
        for b in (
            self.a,
            replace(self.b, x0=500020),
            replace(self.b, epsg=32722),
            replace(self.b, data=self.a.data),
            replace(self.b, identificador=self.a.identificador),
            replace(
                self.b, produto="L9_C2_L2", nir="SR_B5", swir="SR_B7", resolucao_m=30
            ),
        ):
            with self.assertRaises(ValueError):
                comparar(self.a, b, [self.x] * 2, [self.y] * 2)
        with self.assertRaises(ValueError):
            comparar(self.a, self.b, [self.x], [self.y] * 2)
