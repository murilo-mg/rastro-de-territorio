import json
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from rastro.auditoria import _pendencias, auditar
from rastro.geo.conferencia import _headers, _index, conferir_conteudo

SITE = Path(__file__).resolve().parents[1] / "site"
HOJE = datetime(2026, 12, 28, tzinfo=timezone.utc)


class TestAuditoria(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)

    def test_meses_fechados_virada_e_lacuna(self):
        agora = datetime(2027, 2, 1, tzinfo=timezone.utc)
        self.assertEqual(
            _pendencias(["2026-10", "2026-12"], agora),
            ("2027-01", ["2026-11", "2027-01"]),
        )
        with self.assertRaises(ValueError):
            _pendencias(["2026-12"], HOJE)
        with self.assertRaises(ValueError):
            _pendencias(["2005-01"], HOJE)

    def test_recuperacao_sem_sobrescrita(self):
        copia, volta = self.pasta / "copia", self.pasta / "volta"
        a = auditar(SITE, copiar_para=copia, agora=HOJE)
        b = auditar(copia, copiar_para=volta, agora=HOJE)
        self.assertEqual(a, b)
        self.assertEqual((a["meses"], a["deteccoes"]), (16, 13297))
        self.assertEqual(a["meses_pendentes"], [])
        self.assertEqual(a["sem_diagnostico"], [])
        for f in SITE.rglob("*"):
            if f.is_file():
                self.assertEqual(
                    f.read_bytes(), (volta / f.relative_to(SITE)).read_bytes()
                )
        with self.assertRaises(ValueError):
            auditar(copia, copiar_para=volta, agora=HOJE)

    def test_arquivo_alterado_nao_produz_copia(self):
        site, destino = self.pasta / "site", self.pasta / "saida"
        shutil.copytree(SITE, site)
        for relativo in (
            "mapa.html",
            "_headers",
            "index.html",
            "catalogo.json",
            "resumo_mensal.csv",
        ):
            arquivo = site / relativo
            original = arquivo.read_bytes()
            arquivo.write_bytes(original + b" ")
            with self.subTest(arquivo=relativo), self.assertRaises(ValueError):
                auditar(site, copiar_para=destino, agora=HOJE)
            self.assertFalse(destino.exists())
            arquivo.write_bytes(original)

    def test_erro_em_matriz_mesmo_com_html_regenerado(self):
        site = self.pasta / "site"
        shutil.copytree(SITE, site)
        c = json.loads((site / "catalogo.json").read_bytes())
        mapa = json.loads((site / "mapa.json").read_bytes())
        c["resultados"][0]["municipios_diarios"][0]["valores"][0] += 1
        (site / "catalogo.json").write_text(json.dumps(c))
        (site / "index.html").write_bytes(_index(c, mapa))
        with self.assertRaisesRegex(ValueError, "execução verificada"):
            conferir_conteudo(site)

    def test_compatibilidade_dia6_e_csp(self):
        site = self.pasta / "site"
        shutil.copytree(SITE, site)
        c = json.loads((site / "catalogo.json").read_bytes())
        mapa = json.loads((site / "mapa.json").read_bytes())
        dia6 = _index(c, mapa, dia6=True)
        self.assertEqual(
            sha256(dia6).hexdigest(),
            "e65e84101a40e2f6c43ca4ed54b4f8d7132f8f7baad5b0c0ed0647b058553dfc",
        )
        (site / "index.html").write_bytes(dia6)
        with self.assertRaises(ValueError):
            conferir_conteudo(site)
        (site / "_headers").write_text(_headers(dia6=True))
        conferir_conteudo(site)
        (site / "index.html").write_bytes(_index(c, mapa, dia5=True))
        (site / "_headers").write_text(_headers(dia5=True))
        conferir_conteudo(site)
