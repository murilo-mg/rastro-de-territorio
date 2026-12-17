"""Exercita a consulta estática real no Chromium, sem servidor ou rede."""

import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from rastro.execucao import executar_snapshot
from rastro.exportacao import exportar_resultado
from rastro.portal import gerar_portal
from rastro.recorte import Recorte
from rastro.snapshot import criar_snapshot


def conferir():
    fixture = Path(__file__).resolve().parent.parent / "testes/fixtures/focos_sinteticos.csv"
    with tempfile.TemporaryDirectory(prefix="rastro-navegador-") as pasta:
        raiz = Path(pasta)
        snapshot = criar_snapshot(fixture, raiz / "snapshots", reserva_bytes=0)
        resultados = []
        codigo = None
        for mes in ("2025-08", "2025-09"):
            execucao = executar_snapshot(snapshot.diretorio, recorte=Recorte(mes))
            if mes == "2025-08":
                codigo = execucao.agregacoes["por_municipio"][0]["municipio_id"]
            resultado, _ = exportar_resultado(execucao, raiz / "resultados")
            resultados.append(resultado)
        portal = gerar_portal(resultados, raiz / "portal")
        erros = []
        requisicoes_externas = []
        with sync_playwright() as playwright:
            navegador = playwright.chromium.launch(headless=True)
            pagina = navegador.new_page(viewport={"width": 390, "height": 844})
            pagina.on("pageerror", lambda erro: erros.append(str(erro)))
            pagina.on("request", lambda req: requisicoes_externas.append(req.url)
                      if req.url.startswith(("http:", "https:")) else None)
            pagina.goto(portal.as_uri())
            assert pagina.title().startswith("Rastro de Território")
            assert pagina.locator("#resultados tr").count() == 2
            assert pagina.get_by_label("Período").is_enabled()
            assert pagina.get_by_label("Município ou grupo").is_enabled()
            assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")

            pagina.get_by_label("Período").select_option("2025-09")
            assert pagina.locator("#resultados tr:visible .contagem").inner_text() == "1"
            pagina.get_by_label("Período").select_option("2025-08")
            assert pagina.locator("#resultados tr:visible").count() == 1
            assert pagina.locator("#resultados tr:visible .contagem").inner_text() == "2"
            pagina.get_by_label("Município ou grupo").select_option(codigo)
            assert "mes=2025-08" in pagina.url and "municipio=" + codigo in pagina.url
            pagina.reload()
            assert pagina.get_by_label("Período").input_value() == "2025-08"
            assert pagina.get_by_label("Município ou grupo").input_value() == codigo
            assert pagina.locator("#resultados tr:visible .contagem").inner_text() == "2"

            href = pagina.get_by_role("link", name="CSV municipal").first.get_attribute("href")
            assert (portal.parent / href).is_file()
            pagina.get_by_role("link", name="Abrir caderno de 2025-08").click()
            assert "2025-08" in pagina.locator("body").inner_text()

            sem_js = navegador.new_page(java_script_enabled=False)
            sem_js.goto(portal.as_uri())
            assert sem_js.locator("#resultados tr:visible").count() == 2
            sem_js.close()
            navegador.close()
        assert not erros, f"Erros JavaScript: {erros}"
        assert not requisicoes_externas, f"Requisições externas: {requisicoes_externas}"
    print("Portal Chromium: filtros, URL, downloads, celular e fallback sem JavaScript conferidos")


if __name__ == "__main__":
    conferir()
