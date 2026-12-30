"""Contratos da série histórica e da publicação, sem download de arquivos."""

import copy
import csv
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest

from rastro.historico import (
    validar_dados,
    validar_fontes,
    verificar,
    exportar_csv,
    fontes_urls,
    ARQUIVOS,
    horizonte,
)

SITE = Path(__file__).resolve().parents[1] / "site"


class HistoricoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dados = verificar(SITE)
        cls.cat_bytes = (SITE / "catalogo.json").read_bytes()
        cls.cat = json.loads(cls.cat_bytes)
        cls.fontes = json.loads((SITE / "historico/fontes.json").read_bytes())

    def test_recorte_inpe(self):
        d = self.dados["inpe"]
        self.assertEqual(len(d), 29)
        self.assertEqual(sum(r is not None for v in d.values() for r in v), 342)
        self.assertEqual(d["1998"][:5], [None] * 5)
        self.assertIsNone(d["2026"][-1])
        for ano, total in (
            ("1998", 941),
            ("2002", 8395),
            ("2024", 25499),
            ("2025", 4545),
            ("2026", 9250),
        ):
            self.assertEqual(sum(r[0] for r in d[ano] if r is not None), total)
        self.assertEqual(
            self.fontes["registros_por_satelite"]["2002"],
            {"NOAA-12": 44, "AQUA_M-T": 8351},
        )

    def test_area_cobertura(self):
        d = self.dados["mapbiomas"]
        self.assertEqual(len(d), 41)
        self.assertEqual(len(self.dados["codigos"]), 62)
        self.assertEqual(sum(len(s["mensal"]) for s in d.values()), 492)
        for ano, area in (("1985", 10921680), ("2024", 162795387), ("2025", 32415670)):
            self.assertEqual(d[ano]["anual"][0], area)
        self.assertNotIn("2026", d)

    def test_catalogo_e_soma_integridade(self):
        for corrupcao in (
            "soma",
            "sobreposicao",
            "ausencia",
            "area",
            "mensal",
            "codigo",
        ):
            with self.subTest(corrupcao=corrupcao):
                d = copy.deepcopy(self.dados)
                if corrupcao == "soma":
                    d["inpe"]["2000"][0][0] += 1
                elif corrupcao == "sobreposicao":
                    r = d["inpe"]["2025"][7]
                    r[0] += 1
                    r[1] += 1
                elif corrupcao == "ausencia":
                    d["inpe"]["1998"][0] = [0] * 64
                elif corrupcao == "area":
                    d["mapbiomas"]["1985"]["anual"][0] += 100
                elif corrupcao == "mensal":
                    d["mapbiomas"]["1990"]["mensal"][0][1] += 10
                else:
                    d["codigos"].pop()
                with self.assertRaises(ValueError):
                    validar_dados(d, self.cat)

    def test_horizonte_extensivel_sem_cap_120(self):
        cat = copy.deepcopy(self.cat)
        d = copy.deepcopy(self.dados)
        extra = copy.deepcopy(cat["resultados"][-1])
        extra["mes"] = "2027-01"
        cat["resultados"].append(extra)
        self.assertEqual(horizonte(cat), 2027)
        d["inpe"]["2027"] = [self.dados["inpe"]["2026"][10]] + [None] * 11
        validar_dados(d, cat)
        d["inpe"]["2027"][1] = [0] * 64
        with self.assertRaises(ValueError):
            validar_dados(d, cat)

    def test_procedencia(self):
        self.assertEqual(len(fontes_urls()), 30)
        validar_fontes(self.fontes, self.cat_bytes, completo=True)
        for nome in ("1998.zip", "mapbiomas.zip"):
            f = copy.deepcopy(self.fontes)
            f["arquivos"][nome]["url"] = "https://invalid.example"
            with self.assertRaises(ValueError):
                validar_fontes(f, self.cat_bytes)
        with self.assertRaises(ValueError):
            validar_fontes(self.fontes, b"{}")
        f = copy.deepcopy(self.fontes)
        f["meses_catalogo"].pop()
        with self.assertRaises(ValueError):
            validar_fontes(f, self.cat_bytes, completo=True)

    def test_csv_preserva_zero_nulo_e_periodicidade(self):
        for tipo, contagem in (("inpe", 29), ("mapbiomas", 41)):
            raw = exportar_csv(self.dados, tipo)
            self.assertEqual(raw, (SITE / "historico" / (tipo + ".csv")).read_bytes())
            rows = list(csv.DictReader(io.StringIO(raw.decode())))
            self.assertEqual(len(rows), 13 * contagem)
            if tipo == "inpe":
                self.assertEqual(rows[0]["meses_disponiveis"], "7")
                self.assertEqual(rows[1]["estado_AM"], "")
                self.assertEqual(rows[1]["meses_disponiveis"], "0")
                self.assertEqual(rows[0]["estado_AM"], "941")
            else:
                self.assertEqual(rows[0]["estado_AM"], "109216.80")

    def test_publicacao_adulterada(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            for n in ("catalogo.json", "mapa.json"):
                shutil.copyfile(SITE / n, p / n)
            shutil.copytree(SITE / "historico", p / "historico")
            self.assertEqual(verificar(p), self.dados)
            for n in ARQUIVOS:
                arq = p / "historico" / n
                raw = arq.read_bytes()
                arq.write_bytes(raw + b" ")
                with self.assertRaises((ValueError, KeyError)):
                    verificar(p)
                arq.write_bytes(raw)
            (p / "historico" / "extra").touch()
            with self.assertRaises(ValueError):
                verificar(p)

    def test_orcamento_estatico(self):
        novos = list((SITE / "historico").iterdir())
        self.assertEqual(len(novos), 6)
        self.assertLess(sum(p.stat().st_size for p in novos), 2 * 1024**2)
        self.assertLess((SITE / "historico/index.html").stat().st_size, 750 * 1024)
        self.assertLess(
            max(map(len, (SITE / "_headers").read_text().splitlines())), 2000
        )

    def test_importador_csv_referencia_e_deduplicacao(self):
        # Ferramental puro, sem abrir a rede ou depender da planilha XLSM.
        from scripts.importar_historico import csv_inpe
        from zipfile import ZipFile

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "focos.zip"

            def zip_csv(s):
                with ZipFile(path, "w") as z:
                    z.writestr("focos.csv", s)

            header = "latitude,longitude,satelite,pais,estado,municipio,data_pas\n"
            zip_csv(
                header + "-3,-60,NOAA-12,Brasil,Amazonas,Manaus,2002-07-03 10:00:00\n"
                "-3,-60,AQUA_M-T,Brasil,Amazonas,Manaus,2002-07-04 10:00:00\n"
                "-3,-60,NOAA-12,Brasil,Amazonas,Manaus,2002-07-04 10:00:00\n"
            )
            rows, cont = csv_inpe(path, 2002)
            self.assertEqual(rows[6][0], 2)
            self.assertEqual(cont, {"NOAA-12": 1, "AQUA_M-T": 1})
            novo = "lat,lon,id_bdq,foco_id,pais,estado,municipio,data_pas\n"
            linha = "-3,-60,a,b,Brasil,Amazonas,Manaus,2003-01-01 10:00:00\n"
            zip_csv(novo + linha + linha)
            with self.assertRaisesRegex(ValueError, "repetido"):
                csv_inpe(path, 2003)
            zip_csv(novo + linha.replace("Manaus", "Cidade inexistente"))
            with self.assertRaisesRegex(ValueError, "Município sem referência"):
                csv_inpe(path, 2003)

    def test_historico_presente_exige_link_e_csp(self):
        from rastro.geo.conferencia import conferir_conteudo

        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "site"
            shutil.copytree(SITE, p)
            shutil.rmtree(p / "historico")
            with self.assertRaises(ValueError):
                conferir_conteudo(p)
