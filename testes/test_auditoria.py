import json
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from rastro.auditoria import _pendencias, auditar
from rastro.geo.conferencia import _headers, _index, conferir_conteudo
from rastro.geo.formato import canonico, identidade
from rastro.geo.mapa_html import renderizar
from rastro.historico import LINK

SITE = Path(__file__).resolve().parents[1] / "site"
HOJE = datetime(2026, 12, 28, tzinfo=timezone.utc)


def copiar_dia9(site):
    """Recria uma publicação anterior, sem o módulo histórico independente."""
    shutil.copytree(SITE, site)
    shutil.rmtree(site / "historico")
    index = site / "index.html"
    index.write_bytes(index.read_bytes().replace(LINK, b"", 1))
    (site / "_headers").write_text(_headers())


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
        copiar_dia9(site)
        c = json.loads((site / "catalogo.json").read_bytes())
        mapa = json.loads((site / "mapa.json").read_bytes())
        c["resultados"][0]["municipios_diarios"][0]["valores"][0] += 1
        (site / "catalogo.json").write_text(json.dumps(c))
        (site / "index.html").write_bytes(_index(c, mapa))
        with self.assertRaisesRegex(ValueError, "execução verificada"):
            conferir_conteudo(site)

    def test_compatibilidade_dia6_e_csp(self):
        site = self.pasta / "site"
        copiar_dia9(site)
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


    def test_compatibilidade_dia7_e_csp(self):
        site = self.pasta / "site"
        copiar_dia9(site)
        catalogo = json.loads((site / "catalogo.json").read_bytes())
        mapa = json.loads((site / "mapa.json").read_bytes())
        pagina, headers = _index(catalogo, mapa, dia7=True), _headers(dia7=True).encode()
        self.assertEqual(sha256(pagina).hexdigest(), "1f265596ab345640d82bbed7b3fcfe70d27868448d188153451ddf31d91d95c8")
        self.assertEqual(sha256(headers).hexdigest(), "f2694037e56ef90154822aff8f7b7393bf80e6041c96f0584a512f1b4b9d5c87")
        (site / "index.html").write_bytes(pagina)
        with self.assertRaisesRegex(ValueError, "Index ou cabeçalhos"):
            conferir_conteudo(site)
        (site / "_headers").write_bytes(headers)
        conferir_conteudo(site)

    def test_verifica_pares_apesar_de_hashes_regenerados(self):
        site = self.pasta / "site"
        copiar_dia9(site)
        catalogo = json.loads((site / "catalogo.json").read_bytes())
        original = (site / "mapa.json").read_bytes()
        manifesto = json.loads((site / "mapa-manifesto.json").read_bytes())
        for caso in ("duplicado", "origem", "categoria"):
            with self.subTest(caso=caso):
                mapa = json.loads(original)
                diag = mapa["periodos"][0]["diagnostico"]
                if caso == "duplicado":
                    a, b, n = diag["pares_divergentes"][0]
                    self.assertGreater(n, 1)
                    diag["pares_divergentes"][0] = [a, b, n - 1]
                    diag["pares_divergentes"].append([a, b, 1])
                elif caso == "origem":
                    # O par continua entre municípios conhecidos e conserva o total,
                    # mas a nova origem não tem registros informados nesse mês.
                    p = mapa["periodos"][0]
                    a, b, n = diag["pares_divergentes"][0]
                    zero = next(c for c, v in p["inpe"].items() if v == 0 and c != b)
                    diag["pares_divergentes"][0] = [zero, b, n]
                else:
                    diag["comparacao"]["outra"] = 0
                for nome, bruto in {"mapa.json": canonico(mapa)+b"\n", "mapa.html": renderizar(mapa)}.items():
                    (site / nome).write_bytes(bruto)
                    manifesto["arquivos"][nome] = {"sha256": sha256(bruto).hexdigest(), "bytes": len(bruto)}
                manifesto["sha256"] = identidade({k:v for k,v in manifesto.items() if k != "sha256"})
                (site / "mapa-manifesto.json").write_bytes(canonico(manifesto)+b"\n")
                (site / "index.html").write_bytes(_index(catalogo, mapa))
                with self.assertRaisesRegex(ValueError, "Somas espaciais|Pares territoriais"):
                    conferir_conteudo(site)

    def test_categorias_legitimas_sem_comparacao(self):
        # Simula a presença de categorias raras no agregado, sem reprocessar geometria.
        site = self.pasta / "site"
        copiar_dia9(site)
        catalogo = json.loads((site / "catalogo.json").read_bytes())
        mapa = json.loads((site / "mapa.json").read_bytes())
        meta = json.loads((site / "mapa-manifesto.json").read_bytes())
        c = mapa["periodos"][0]["diagnostico"]["comparacao"]
        for categoria in (
            "ambiguo_fronteira", "indeterminado_topologia",
            "origem_ausente", "origem_nao_reconhecida",
        ):
            c["correspondencia"] -= 1
            c[categoria] = 1
        for nome, bruto in {
            "mapa.json": canonico(mapa)+b"\n", "mapa.html": renderizar(mapa),
        }.items():
            (site / nome).write_bytes(bruto)
            meta["arquivos"][nome] = {"sha256": sha256(bruto).hexdigest(), "bytes": len(bruto)}
        meta["sha256"] = identidade({k:v for k,v in meta.items() if k != "sha256"})
        (site / "mapa-manifesto.json").write_bytes(canonico(meta)+b"\n")
        (site / "index.html").write_bytes(_index(catalogo, mapa))
        conferir_conteudo(site)
