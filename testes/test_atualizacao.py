import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rastro.atualizacao import atualizar_periodos, meses_entre
from rastro.caderno import gerar_caderno
from rastro.coleta import url_mensal
from rastro.execucao import _hash_manifesto, executar_snapshot
from rastro.exportacao import exportar_resultado
from rastro.leitor import CAMPOS, ler_csv
from rastro.portal import gerar_portal
from rastro.recorte import Recorte
from rastro.resultado import verificar_resultado
from rastro.snapshot import criar_snapshot, verificar_snapshot
from test_leitor import FIXTURE, exemplo


class TestAtualizacao(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def resultado(self, mes="2025-08", linhas=None):
        arquivo = self.raiz / "entrada.csv"
        if linhas is None:
            arquivo.write_bytes(FIXTURE.read_bytes())
        else:
            with arquivo.open("w") as f:
                w = csv.DictWriter(f, fieldnames=CAMPOS)
                w.writeheader()
                w.writerows(linhas)
        s = criar_snapshot(arquivo, self.raiz / "snapshots", reserva_bytes=0)
        return executar_snapshot(s.diretorio, recorte=Recorte(mes))

    def test_calendarios_e_limites_do_mes(self):
        for mes, ultimo, n in [("2024-02", "29", 29), ("2025-02", "28", 28),
                               ("2025-04", "30", 30), ("2025-12", "31", 31)]:
            with self.subTest(mes=mes):
                recorte = Recorte(mes)
                r = self.resultado(mes, [exemplo(data_hora_gmt=mes + "-01 00:00:00"),
                                        exemplo(id="fim", data_hora_gmt=recorte.fim.isoformat())])
                self.assertEqual(r.resumo["selecionadas"], 1)
                dias = r.agregacoes["por_dia_utc"]
                self.assertEqual(len(dias), n)
                self.assertEqual(dias[-1]["dia_utc"], mes + "-" + ultimo)
                pasta, _ = exportar_resultado(r, self.raiz / "resultados")
                self.assertEqual(verificar_resultado(pasta).execucao.execucao_sha256, r.execucao_sha256)
                html, _ = gerar_caderno(pasta, self.raiz / (mes + ".html"))
                texto = html.read_text()
                self.assertIn(mes, texto)
                self.assertNotIn("agosto", texto)
                self.assertIn(f"Os {n} dias UTC", texto)

    def test_intervalo_incremental_e_reuso_sem_nova_coleta(self):
        self.assertEqual(meses_entre("2025-12", "2026-02"),
                         ["2025-12", "2026-01", "2026-02"])
        with self.assertRaisesRegex(ValueError, "posterior"):
            meses_entre("2025-09", "2025-08")
        with self.assertRaisesRegex(ValueError, "120 meses"):
            meses_entre("2010-01", "2026-12")
        resultados = self.raiz / "resultados-existentes"
        resultados.mkdir()
        p, _ = exportar_resultado(self.resultado(), resultados)
        with patch("rastro.atualizacao.coletar_mes", side_effect=AssertionError("não deveria coletar")):
            pagina = atualizar_periodos("2025-08", "2025-08", resultados=resultados,
                                        coletas=self.raiz / "coletas", saida=self.raiz / "portal-novo")
        self.assertTrue(pagina.is_file())
        self.assertEqual(json.loads((pagina.parent / "catalogo.json").read_text())["versao_portal"], 4)
        self.assertTrue(p.is_dir())

    def test_recortes_invalidos(self):
        for mes in ["2025-13", "2025-00", "25-08", "2025-8", "2025-08/../../", "2000-01", None, True]:
            with self.subTest(mes=mes), self.assertRaises(ValueError):
                Recorte(mes)

    def test_recorte_de_manifesto_recusa_intervalo_arbitrario(self):
        for campo, valor in [("estado_id", True), ("satelite", "OUTRO"),
                             ("fim_exclusive", "2025-09-02T00:00:00+00:00")]:
            m = Recorte().descricao
            m[campo] = valor
            with self.assertRaises(ValueError):
                Recorte.do_manifesto(m)

    def test_troca_de_bytes_apos_verificacao_nao_publica(self):
        self.resultado()
        snap = next(p for p in (self.raiz / "snapshots").iterdir() if p.is_dir())
        def adulterar(*a, **kw):
            s = verificar_snapshot(*a, **kw)
            original = s.diretorio / "original.csv"
            original.chmod(0o600)
            original.write_bytes(original.read_bytes().replace(b"AQUA_M-T", b"OUTRO___"))
            return s
        with patch("rastro.execucao.verificar_snapshot", side_effect=adulterar):
            with self.assertRaisesRegex(ValueError, "bytes consumidos"):
                executar_snapshot(snap)

    def test_leitor_recusa_link_e_fifo(self):
        link = self.raiz / "link.csv"
        link.symlink_to(FIXTURE)
        with self.assertRaises(OSError):
            list(ler_csv(link))
        import os
        fifo = self.raiz / "fifo"
        os.mkfifo(fifo)
        with self.assertRaises(ValueError):
            list(ler_csv(fifo))

    def test_exportacao_grande_falha_antes_de_publicar(self):
        r = self.resultado()
        with patch("rastro.exportacao.LIMITE_ARTEFATO", 50):
            with self.assertRaisesRegex(ValueError, "Artefato excede"):
                exportar_resultado(r, self.raiz / "saida")
        self.assertFalse((self.raiz / "saida").exists())

    def test_limite_nomes_interrompe_agregacao(self):
        with patch("rastro.agregacoes.LIMITE_NOMES_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "limite de nomes"):
                self.resultado()

    def test_regras_4_permanecem_legiveis(self):
        r = self.resultado()
        r.manifesto.update(versao_manifesto_execucao=3, versao_regras=4)
        from dataclasses import replace
        r = replace(r, execucao_sha256=_hash_manifesto(r.manifesto))
        p, _ = exportar_resultado(r, self.raiz / "resultados")
        self.assertEqual(verificar_resultado(p).execucao.manifesto["versao_regras"], 4)

    def test_portal_dois_meses_downloads_validos(self):
        caminhos = [exportar_resultado(self.resultado(mes), self.raiz / "resultados")[0]
                    for mes in ("2025-08", "2025-09")]
        entrada = gerar_portal(caminhos, self.raiz / "portal")
        catalogo = json.loads((entrada.parent / "catalogo.json").read_text())
        self.assertEqual(catalogo["versao_portal"], 4)
        self.assertEqual([r["mes"] for r in catalogo["resultados"]], ["2025-08", "2025-09"])
        self.assertEqual([r["deteccoes"] for r in catalogo["resultados"]], [2, 1])
        self.assertEqual(len(catalogo["resultados"][0]["dias"]), 31)
        self.assertEqual(len(catalogo["resultados"][0]["municipios_diarios"][0]["valores"]), 31)
        for r in catalogo["resultados"]:
            verificar_resultado(entrada.parent / "resultados" / r["execucao_sha256"])
        self.assertIn("Cobertura observacional desconhecida", entrada.read_text())
        self.assertIn("Sintética", entrada.read_text())
        self.assertIn("id=\"serie-diaria\"", entrada.read_text())
        self.assertIn("id=\"ranking\"", entrada.read_text())
        cabecalhos = (entrada.parent / "_headers").read_text()
        self.assertIn("X-Content-Type-Options: nosniff", cabecalhos)
        self.assertIn("frame-ancestors 'none'", cabecalhos)
        self.assertIn("connect-src 'none'", cabecalhos)

    def test_portal_recusa_mes_duplicado_e_limpa_temporario(self):
        p, _ = exportar_resultado(self.resultado(), self.raiz / "resultados")
        with self.assertRaisesRegex(ValueError, "mais de um resultado"):
            gerar_portal([p, p], self.raiz / "portal")
        self.assertFalse((self.raiz / "portal").exists())
        self.assertFalse(list(self.raiz.glob(".rastro-portal-*")))

    def test_portal_preserva_destino_existente(self):
        p, _ = exportar_resultado(self.resultado(), self.raiz / "resultados")
        entrada = gerar_portal([p], self.raiz / "portal")
        antes = entrada.read_bytes()
        with self.assertRaisesRegex(ValueError, "já existe"):
            gerar_portal([p], entrada.parent)
        self.assertEqual(antes, entrada.read_bytes())

    def test_portal_limite_total_falha_sem_saida(self):
        p, _ = exportar_resultado(self.resultado(), self.raiz / "resultados")
        with patch("rastro.portal.LIMITE_PORTAL", 50), self.assertRaises(ValueError):
            gerar_portal([p], self.raiz / "portal")
        self.assertFalse((self.raiz / "portal").exists())

    def test_portal_associa_aquisicao_apenas_ao_snapshot_correto(self):
        r = self.resultado(linhas=[exemplo(id="coleta-portal")])
        p, _ = exportar_resultado(r, self.raiz / "resultados")
        meta = {"url": url_mensal("2025-08"), "bytes": r.manifesto["snapshot"]["bytes"],
                "sha256": r.snapshot_sha256, "acesso_em_utc": "2026-12-16T12:00:00+00:00",
                "etag": "", "last_modified": "", "mes": "2025-08", "linhas": 1,
                "versao_coleta": 1, "fonte": "INPE / Programa Queimadas", "licenca": "CC-BY-SA-4.0"}
        registro = self.raiz / "aquisicao.json"
        registro.write_text(json.dumps(meta))
        entrada = gerar_portal([p], self.raiz / "portal", aquisicoes=[registro])
        catalogo = json.loads((entrada.parent / "catalogo.json").read_text())
        self.assertEqual(catalogo["resultados"][0]["aquisicao"]["sha256"], r.snapshot_sha256)
        self.assertEqual(catalogo["resultados"][0]["origem"], "coleta_registrada")
        self.assertIn("Coleta INPE registrada", entrada.read_text())
        meta["sha256"] = "0" * 64
        registro.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "sem resultado correspondente"):
            gerar_portal([p], self.raiz / "portal-invalido", aquisicoes=[registro])
        self.assertFalse((self.raiz / "portal-invalido").exists())

    def test_portal_recusa_aquisicao_insegura(self):
        r = self.resultado()
        p, _ = exportar_resultado(r, self.raiz / "resultados")
        registro = self.raiz / "aquisicao.json"
        registro.write_bytes(b"x" * 4097)
        with self.assertRaisesRegex(ValueError, "excede o limite"):
            gerar_portal([p], self.raiz / "portal", aquisicoes=[registro])
        registro.write_text('{"mes":"2025-08","mes":"2025-08"}')
        with self.assertRaisesRegex(ValueError, "Chave duplicada"):
            gerar_portal([p], self.raiz / "portal", aquisicoes=[registro])
        registro.unlink()
        registro.symlink_to(self.raiz / "outro.json")
        with self.assertRaises(OSError):
            gerar_portal([p], self.raiz / "portal", aquisicoes=[registro])

    def test_portal_escapa_xss(self):
        r = self.resultado(linhas=[exemplo(municipio='</script><script>alert("x")</script>')])
        p, _ = exportar_resultado(r, self.raiz / "resultados")
        entrada = gerar_portal([p], self.raiz / "portal")
        caderno = next((entrada.parent / "cadernos").glob("*.html")).read_text()
        self.assertNotIn('</script><script>alert', caderno)
        self.assertIn('\\u003c/script\\u003e', caderno)
        self.assertNotIn("unsafe-inline", caderno)
