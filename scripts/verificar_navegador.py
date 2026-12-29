"""Exercita a consulta estática real no Chromium, sem servidor ou rede."""

import tempfile
import json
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
            assert pagina.locator("#mes").is_enabled()
            assert pagina.locator("#municipio").is_enabled()
            assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert pagina.locator("#serie-mensal [data-mes]").count() == 2
            assert pagina.locator("#diario-box").is_hidden()
            assert pagina.locator("#ranking li").count() >= 1
            assert pagina.locator("#hash-execucao").inner_text() != "—"

            pagina.locator("#mes").select_option("2025-09")
            assert pagina.locator("#resultados tr:visible .contagem").inner_text() == "1"
            pagina.locator("#mes").select_option("2025-08")
            assert pagina.locator("#resultados tr:visible").count() == 1
            assert pagina.locator("#resultados tr:visible .contagem").inner_text() == "2"
            pagina.locator("#municipio").select_option(codigo)
            assert "mes=2025-08" in pagina.url and "municipio=" + codigo in pagina.url
            assert codigo in pagina.locator("#serie-diaria").get_attribute("aria-label")
            pagina.get_by_label("Buscar município").fill(codigo)
            assert pagina.locator("#ranking li").count() == 1
            pagina.get_by_label("Buscar município").fill("")
            pagina.reload()
            assert pagina.locator("#mes").input_value() == "2025-08"
            assert pagina.locator("#municipio").input_value() == codigo
            assert pagina.locator("#resultados tr:visible .contagem").inner_text() == "2"

            pagina.locator("#resultados tr:visible details summary").click()
            href = pagina.get_by_role("link", name="CSV municipal").first.get_attribute("href")
            assert (portal.parent / href).is_file()
            pagina.get_by_role("link", name="Abrir caderno de 2025-08").click()
            assert "2025-08" in pagina.locator("body").inner_text()

            sem_js = navegador.new_page(java_script_enabled=False)
            sem_js.goto(portal.as_uri())
            assert sem_js.locator("#resultados tr:visible").count() == 2
            sem_js.close()

            raiz_projeto = Path(__file__).resolve().parent.parent
            site = raiz_projeto / "site"
            catalogo_site = json.loads((site / "catalogo.json").read_text())
            painel = navegador.new_page(viewport={"width": 390, "height": 844})
            painel.on("pageerror", lambda erro: erros.append(str(erro)))
            painel.goto((site / "index.html").as_uri() + "?mes=2026-09&municipio=1300086")
            assert painel.locator("#mes").input_value() == "2026-09"
            assert painel.locator("#municipio").input_value() == "1300086"
            esperado = next(r for r in catalogo_site["resultados"] if r["mes"] == "2026-09")
            grupo = next((g for g in esperado["municipios"] if g["codigo"] == "1300086"), None)
            assert painel.locator("#met-total").inner_text() == f"{grupo['deteccoes'] if grupo else 0:,}".replace(",", ".")
            assert painel.locator("#diario-box").is_visible()
            assert painel.locator("#serie-diaria .barra-tempo, #serie-diaria .zero").count() == 30
            assert painel.locator("#mapa-atlas path.limite").count() == 62
            mapa = painel.locator("#mapa-atlas")
            vista = mapa.get_attribute("viewBox")
            painel.locator("#mapa-mais").click()
            assert mapa.get_attribute("viewBox") != vista
            assert "Escala projetada:" in painel.locator("#escala-metrica").get_attribute("aria-label")
            mapa.focus()
            antes = mapa.get_attribute("viewBox")
            painel.keyboard.press("ArrowRight")
            assert mapa.get_attribute("viewBox") != antes
            painel.locator("#mapa-reset").click()
            assert mapa.get_attribute("viewBox") == vista
            painel.locator("#mapa-modo").select_option("diferenca")
            assert painel.locator("#delta-legenda").is_visible()
            painel.locator("#mapa-modo").select_option("espacial")
            assert painel.locator("#mapa-legenda").is_visible()
            painel.locator("#mapa-modo").select_option("inpe")
            mapa.locator("path[data-municipio='1300086']").focus()
            assert "X rel." in painel.locator("#mapa-coordenadas").inner_text() or "E " in painel.locator("#mapa-coordenadas").inner_text()
            painel.locator("#mes").focus()

            painel.goto((site / "index.html").as_uri() + "?municipio=1303403")
            assert painel.locator("#met-total").inner_text() == "247"
            assert painel.locator("#met-dias").inner_text() == "52"
            assert painel.locator("#ranking li.ativa .ranking-pos").inner_text() == "16."
            assert painel.locator("#diario-box").is_hidden()
            painel.locator("#intervalo summary").click()
            painel.locator("#inicio").select_option("2026-09")
            painel.locator("#fim").select_option("2026-11")
            painel.locator("#aplicar-intervalo").click()
            assert painel.locator("#met-total").inner_text() == "189"
            assert "42" in painel.locator("#comparativo-ano").inner_text()
            painel.locator("#comparacao summary").click()
            painel.locator("#comparar").select_option("1300706")
            assert painel.locator("#legenda-comparacao").is_visible()
            painel.locator("#comparacao summary").click()
            painel.locator("#serie-mensal [data-mes='2026-11']").focus()
            painel.keyboard.press("Enter")
            assert painel.locator("#mes").input_value() == "2026-11"
            assert painel.locator("#met-total").inner_text() == "90"
            painel.locator("#mes-anterior").click()
            assert painel.locator("#mes").input_value() == "2026-10"
            assert painel.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert len(catalogo_site["resultados"]) >= 12
            painel.goto((site / "index.html").as_uri() + "#sinais")
            assert "16 picos em 226" in painel.locator("#sinais-resumo").inner_text()
            assert "69 semanas completas" in painel.locator("#semanas-resumo").inner_text()
            assert painel.locator("#sensibilidade-todas").inner_text() == "9"
            assert painel.locator("#sensibilidade-variaveis").inner_text() == "12"
            assert painel.locator("#sensibilidade-incompletas").inner_text() == "11"
            assert "121 divergências" in painel.locator("#divergencias-resumo").inner_text()
            assert "62 até 1.000 m" in painel.locator("#divergencias-raio").inner_text()
            painel.locator("#raio-investigacao").select_option("3000")
            assert "99 até 3.000 m" in painel.locator("#divergencias-raio").inner_text()
            assert painel.locator("#divergencias-ate").get_attribute("value") == "99"
            painel.locator("#sensibilidade-box summary").click()
            assert painel.locator("#sensibilidade-lista tr:visible").count() == 32
            painel.locator("#semanas-box summary").click()
            assert painel.locator("#semanas-lista tr:visible").count() == 69
            painel.locator("#pares-box summary").click()
            assert painel.locator("#pares-lista tr:visible").count() > 0
            assert painel.evaluate("document.documentElement.scrollWidth <= innerWidth")
            painel.locator("#municipio").select_option("1303403")
            assert painel.locator("#divergencias-distancias").is_hidden()
            painel.locator("#municipio").select_option("")
            assert "raio=3000" in painel.url
            assert "1.461 de 3.041" in painel.locator("#h3-resumo").inner_text()
            painel.locator("#minimo-h3").select_option("5")
            assert "89 de 3.041" in painel.locator("#h3-resumo").inner_text()
            painel.locator("#janela-sinais").select_option("14")
            assert painel.locator("#picos-lista tr").count() == 28
            painel.reload()
            assert painel.locator("#janela-sinais").input_value() == "14"
            assert painel.locator("#minimo-h3").input_value() == "5"
            assert painel.locator("#raio-investigacao").input_value() == "3000"
            assert painel.evaluate("document.documentElement.scrollWidth <= innerWidth")
            painel.locator("#picos-lista button").first.press("Enter")
            assert painel.locator("#mes").input_value() == "2026-11"
            assert painel.locator("#serie-diaria .dia-pico").count() > 0
            assert painel.locator("#h3-visual").is_hidden()
            painel.goto((site / "index.html").as_uri() + "?janela=42#investigacao-avancada")
            painel.locator("#sensibilidade-box summary").click()
            painel.locator("#sensibilidade-lista button").first.press("Enter")
            assert painel.locator("#serie-diaria .dia-pico").count() > 0
            assert painel.locator("#serie-diaria").evaluate("el => document.activeElement === el")
            painel.set_viewport_size({"width": 1280, "height": 850})
            painel.goto((site / "index.html").as_uri() + "#investigacao-avancada")
            assert painel.locator("#sensibilidade-todas").inner_text() == "9"
            assert painel.evaluate("document.documentElement.scrollWidth <= innerWidth")
            painel.close()
            navegador.close()
        assert not erros, f"Erros JavaScript: {erros}"
        assert not requisicoes_externas, f"Requisições externas: {requisicoes_externas}"
    print("Portal Chromium: filtros, URL, downloads, celular e fallback sem JavaScript conferidos")


if __name__ == "__main__":
    conferir()
