import importlib.util
import tempfile
import unittest
from pathlib import Path

from rastro.execucao import executar_snapshot
from rastro.exportacao import exportar_resultado
from rastro.snapshot import criar_snapshot
from test_leitor import FIXTURE

DISPONIVEL = importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx")


@unittest.skipUnless(DISPONIVEL, 'Instale os extras api e dev para testar HTTP')
class TestAPI(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from rastro.api import criar_app
        self.Client = TestClient
        self.criar_app = criar_app
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        s = criar_snapshot(FIXTURE, self.raiz / "snapshots", reserva_bytes=0)
        self.r = executar_snapshot(s.diretorio)
        self.pasta, _ = exportar_resultado(self.r, self.raiz / "resultados")
        self.app = criar_app([self.pasta])
        self.client = TestClient(self.app, base_url="http://localhost")
        self.addCleanup(self.client.close)

    def test_periodos_e_cache_condicional(self):
        r = self.client.get("/v1/periodos")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["periodos"][0]["deteccoes"], 2)
        cache = self.client.get("/v1/periodos", headers={"If-None-Match": r.headers["etag"]})
        self.assertEqual(cache.status_code, 304)
        self.assertEqual(cache.content, b"")
        head = self.client.head("/v1/periodos")
        self.assertEqual(head.status_code, 200)
        self.assertEqual(head.content, b"")
        self.assertEqual(head.headers["content-length"], r.headers["content-length"])

    def test_municipios_referencia_e_ranking(self):
        self.assertEqual(len(self.client.get("/v1/municipios").json()["municipios"]), 62)
        r = self.client.get("/v1/meses/2025-08/municipios?limite=1")
        self.assertEqual(len(r.json()["grupos"]), 1)
        self.assertEqual(r.json()["grupos"][0]["deteccoes"], 2)
        self.assertEqual(self.client.get("/v1/meses/2025-08/municipios?offset=1").json()["grupos"], [])

    def test_serie_do_estado_e_municipio(self):
        codigo = self.r.agregacoes["por_municipio"][0]["municipio_id"]
        for query in ["", "?municipio_id=" + codigo]:
            r = self.client.get("/v1/meses/2025-08/serie" + query)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(len(r.json()["dias"]), 31)
            self.assertEqual(sum(d["deteccoes"] for d in r.json()["dias"]), 2)
        self.assertEqual(self.client.get("/v1/meses/2025-08/serie?municipio_id=1399999").status_code, 404)

    def test_serie_mensal_intervalo_explica_lacunas_sem_zerar(self):
        r = self.client.get("/v1/serie?inicio=2025-08&fim=2025-10")
        self.assertEqual(r.status_code, 200)
        corpo = r.json()
        self.assertEqual([p["mes"] for p in corpo["meses_disponiveis"]], ["2025-08"])
        self.assertEqual(corpo["meses_sem_resultado"], ["2025-09", "2025-10"])
        self.assertEqual(corpo["meses_disponiveis"][0]["deteccoes"], 2)
        self.assertEqual(self.client.get("/v1/serie?inicio=2025-10&fim=2025-08").status_code, 422)
        self.assertEqual(self.client.get("/v1/serie?inicio=2003-01&fim=2026-12").status_code, 422)

    def test_download_coincide_com_exportacao(self):
        r = self.client.get("/v1/meses/2025-08/downloads/por_dia.csv")
        self.assertEqual(r.content, (self.pasta / "por_dia.csv").read_bytes())
        self.assertIn("attachment", r.headers["content-disposition"])

    def test_parametros_invalidos(self):
        for path in ["municipios?limite=101", "municipios?offset=-1", "serie?municipio_id=../../../etc/passwd",
                     "municipios?busca=" + "a" * 101]:
            self.assertEqual(self.client.get("/v1/meses/2025-08/" + path).status_code, 422)

    def test_host_nao_confiavel_e_escrita_recusados(self):
        self.assertEqual(self.client.get("/healthz", headers={"Host": "evil.example"}).status_code, 400)
        for method in ["POST", "PUT", "DELETE", "PATCH", "TRACE"]:
            r = self.client.request(method, "/v1/periodos")
            self.assertEqual(r.status_code, 405)
            self.assertEqual(r.headers["x-content-type-options"], "nosniff")

    def test_sem_cors_permissivo_nem_documentacao_remota(self):
        r = self.client.get("/v1/periodos", headers={"Origin": "https://evil.example"})
        self.assertNotIn("access-control-allow-origin", r.headers)
        self.assertEqual(self.client.get("/docs").status_code, 404)
        self.assertEqual(self.client.get("/openapi.json").status_code, 200)

    def test_corpo_e_url_grande_recusados(self):
        self.assertEqual(self.client.request("GET", "/v1/periodos", content=b"x").status_code, 413)
        self.assertEqual(self.client.get("/v1/periodos?x=" + "a" * 2048).status_code, 414)

    def test_arquivos_arbitrarios_nao_sao_servidos(self):
        for arquivo in ["contexto.json", "original.csv", ".env", "..%2F..%2Fetc%2Fpasswd"]:
            self.assertEqual(self.client.get("/v1/meses/2025-08/downloads/" + arquivo).status_code, 404)

    def test_quota_nao_confia_em_x_forwarded_for(self):
        with self.Client(self.criar_app([self.pasta], por_minuto=2), base_url="http://localhost") as c:
            self.assertEqual(c.get("/healthz").status_code, 200)
            self.assertEqual(c.get("/healthz").status_code, 200)
            r = c.get("/healthz", headers={"X-Forwarded-For": "8.8.8.8"})
            self.assertEqual(r.status_code, 429)
            self.assertIn("retry-after", r.headers)

    def test_arquivo_alterado_apos_partida_nao_muda_resposta(self):
        caminho = self.pasta / "por_dia.csv"
        antes = caminho.read_bytes()
        caminho.write_bytes(b"adulterado")
        self.assertEqual(self.client.get("/v1/meses/2025-08/downloads/por_dia.csv").content, antes)
        with self.assertRaises(ValueError):
            self.criar_app([self.pasta])

    def test_api_recusa_mes_duplicado_e_host_coringa(self):
        with self.assertRaises(ValueError):
            self.criar_app([self.pasta, self.pasta])
        with self.assertRaises(ValueError):
            self.criar_app([self.pasta], hosts=["*"])
