import io
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from rastro.coleta import SemRedirecionamento, _baixar, coletar_mes, ler_aquisicao, url_mensal
from rastro.execucao import executar_snapshot
from rastro.exportacao import exportar_resultado
from rastro.portal import gerar_portal
from rastro.snapshot import verificar_snapshot
from test_leitor import FIXTURE


class Resposta(io.BytesIO):
    def __init__(self, conteudo, tipo="text/csv", tamanho=None, status=200, url=None):
        super().__init__(conteudo)
        self.headers = Message()
        self.headers["Content-Type"] = tipo
        if tamanho is not None:
            self.headers["Content-Length"] = str(tamanho)
        self.status = status
        self.url = url or url_mensal("2025-08")

    def geturl(self):
        return self.url


class TestColeta(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def baixar(self, resposta, limite=100000):
        with patch("rastro.coleta.time.monotonic", return_value=0):
            return _baixar(url_mensal("2025-08"), self.raiz / "csv", lambda *a, **k: resposta, limite, 180)

    def test_url_fixa_e_mes_encerrado(self):
        self.assertTrue(url_mensal("2025-08").endswith("/focos_mensal_br_202508.csv"))
        for valor in ["9998-12", "http://127.0.0.1", "../2025-08", "2025-08?x=1"]:
            with self.assertRaises(ValueError):
                url_mensal(valor)

    def test_redirecionamento_para_rede_privada_recusado(self):
        with self.assertRaisesRegex(ValueError, "Redirecionamento"):
            SemRedirecionamento().redirect_request(None, None, 302, "", {}, "http://127.0.0.1/")

    def test_download_verifica_bytes_e_metadados(self):
        b = FIXTURE.read_bytes()
        meta = self.baixar(Resposta(b, tamanho=len(b)))
        self.assertEqual(meta["bytes"], len(b))
        self.assertEqual((self.raiz / "csv").read_bytes(), b)

    def test_download_truncado(self):
        with self.assertRaisesRegex(ValueError, "incompleto"):
            self.baixar(Resposta(b"id", tamanho=100))

    def test_download_html_nao_e_csv(self):
        with self.assertRaisesRegex(ValueError, "não é um CSV"):
            self.baixar(Resposta(b"<html>erro</html>", tipo="text/html"))

    def test_download_excede_limite_sem_content_length(self):
        with self.assertRaisesRegex(ValueError, "limite de bytes"):
            self.baixar(Resposta(b"x" * 101), limite=100)

    def test_download_content_length_enorme(self):
        with self.assertRaisesRegex(ValueError, "Content-Length"):
            self.baixar(Resposta(b"x", tamanho=100001))

    def test_download_comprimido_recusado(self):
        r = Resposta(b"x")
        r.headers["Content-Encoding"] = "gzip"
        with self.assertRaisesRegex(ValueError, "comprimido"):
            self.baixar(r)

    def test_destino_da_resposta_nao_pode_mudar(self):
        with self.assertRaisesRegex(ValueError, "inesperada"):
            self.baixar(Resposta(b"x", url="https://outro.example/"))

    def test_prazo_excedido(self):
        with patch("rastro.coleta.time.monotonic", return_value=181), self.assertRaisesRegex(ValueError, "Prazo"):
            _baixar(url_mensal("2025-08"), self.raiz / "csv", lambda *a, **k: Resposta(b"x"), 100, 180)

    def test_coleta_completa_preserva_snapshot_e_proveniencia(self):
        with patch("rastro.coleta.build_opener") as abrir:
            abrir.return_value.open.return_value = Resposta(FIXTURE.read_bytes())
            s = coletar_mes("2025-08", self.raiz / "coletas", reserva_bytes=0)
        self.assertEqual(verificar_snapshot(s, perfil="mensal").bytes, len(FIXTURE.read_bytes()))
        registro = s.parent.parent / "aquisicao.json"
        self.assertEqual(ler_aquisicao(registro)["sha256"], s.name)
        resultado = executar_snapshot(s, perfil="mensal")
        pasta, _ = exportar_resultado(resultado, self.raiz / "resultados")
        pagina = gerar_portal([pasta], self.raiz / "portal", aquisicoes=[registro])
        self.assertIn(s.name, (pagina.parent / "catalogo.json").read_text())

    def test_coleta_sem_cabecalho_nao_publica(self):
        with patch("rastro.coleta.build_opener") as abrir:
            abrir.return_value.open.return_value = Resposta(b"erro\n")
            with self.assertRaises(ValueError):
                coletar_mes("2025-08", self.raiz / "coletas", reserva_bytes=0)
        self.assertEqual([p for p in (self.raiz / "coletas").iterdir() if p.is_dir()], [])

    def test_retentativas_limitadas(self):
        with patch("rastro.coleta.build_opener") as abrir, patch("rastro.coleta.time.sleep"):
            abrir.return_value.open.side_effect = URLError("indisponivel")
            with self.assertRaisesRegex(ValueError, "tentativas"):
                coletar_mes("2025-08", self.raiz / "coletas", reserva_bytes=0)
            self.assertEqual(abrir.return_value.open.call_count, 3)

    def test_404_nao_repete(self):
        with patch("rastro.coleta.build_opener") as abrir:
            abrir.return_value.open.side_effect = HTTPError(url_mensal("2025-08"), 404, "", {}, None)
            with self.assertRaisesRegex(ValueError, "HTTP 404"):
                coletar_mes("2025-08", self.raiz / "coletas", reserva_bytes=0)
            self.assertEqual(abrir.return_value.open.call_count, 1)
