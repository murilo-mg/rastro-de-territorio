"""Valida a publicação cartográfica real em Chromium, offline e via HTTP com CSP."""

import argparse
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


def conferir(executavel=None):
    site = Path(__file__).resolve().parent.parent / "site"
    dados = json.loads((site / "mapa.json").read_bytes())
    p = next(p for p in dados["periodos"] if p["mes"] == "2026-09")
    codigo = max(p["inpe"], key=p["inpe"].get)
    erros, externos = [], []
    csp = next(
        line.split(": ", 1)[1]
        for line in (site / "_headers").read_text().splitlines()
        if "Content-Security-Policy:" in line
    )

    class Handler(SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Content-Security-Policy", csp)
            super().end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(site))
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    http = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, executable_path=executavel
            )
            for base in (site.as_uri() + "/", http):
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.on("pageerror", lambda e: erros.append(str(e)))
                page.on(
                    "console",
                    lambda m: (
                        erros.append(m.text)
                        if "Content Security Policy" in m.text
                        else None
                    ),
                )
                page.on(
                    "request",
                    lambda r: (
                        externos.append(r.url)
                        if r.url.startswith(("https:", "http:"))
                        and not r.url.startswith(http)
                        else None
                    ),
                )
                page.goto(base + "mapa.html?mes=2026-09")
                assert page.locator("#mes").is_enabled()
                assert page.locator("#total").inner_text() == f"{p['total']:,}".replace(
                    ",", "."
                )
                assert page.locator("#mapa path.mun").count() == 62
                assert page.locator("#municipios-tabela tr").count() == 62
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                page.locator("#municipio").select_option(codigo)
                assert (
                    dados["municipios"][codigo]["nome"]
                    in page.locator("#selecao").inner_text()
                )
                assert "municipio=" + codigo in page.url
                assert page.locator("path.mun.selected").count() == 1
                before = page.locator("#mapa").get_attribute("viewBox")
                page.locator("#zoom-mun").click()
                assert page.locator("#mapa").get_attribute("viewBox") != before
                page.locator("#zoom-reset").click()
                page.locator("#modo").select_option("espacial")
                assert page.locator("#mapa circle").count() == len(
                    p["diagnostico"]["espaciais"]
                )
                page.locator("#modo").select_option("h3")
                assert page.locator("#mapa path.hex").count() == len(
                    p["diagnostico"]["h3"]
                )
                first = p["diagnostico"]["h3"][0][0]
                page.locator("#celula").select_option(first)
                assert first in page.locator("#celula-detalhe").inner_text()
                assert page.locator("#mapa path.hex.selected").count() == 1
                page.locator("#mes").select_option("2025-12")
                assert page.locator("#divergencias").inner_text() == "0"
                assert page.locator("#pares-vazio").is_visible()
                page.locator("#modo").select_option("inpe")
                page.locator("#link-detalhe").click()
                assert "index.html?mes=2025-12" in page.url
                assert page.locator("#mes").input_value() == "2025-12"
                page.get_by_role(
                    "link", name="Explorar mapa territorial e diagnóstico espacial"
                ).click()
                assert page.locator("#mes").is_enabled()
                page.close()
            caderno = browser.new_page()
            caderno.on("pageerror", lambda e: erros.append(str(e)))
            caderno.on(
                "console",
                lambda m: (
                    erros.append(m.text)
                    if "Content Security Policy" in m.text
                    else None
                ),
            )
            caderno.goto(http + "cadernos/" + p["execucao_sha256"] + ".html")
            assert caderno.locator("#busca").is_enabled()
            caderno.locator("#busca").fill(codigo)
            assert caderno.locator("#municipios tr").count() == 1
            caderno.close()
            nojs = browser.new_page(java_script_enabled=False)
            nojs.goto(http + "mapa.html")
            assert nojs.locator("noscript").is_visible()
            assert nojs.locator("table tbody tr:visible").count() == len(
                dados["periodos"]
            )
            assert nojs.get_by_role(
                "link", name="Dados cartográficos (JSON)"
            ).is_visible()
            nojs.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    assert not erros, f"Erros JavaScript/CSP: {erros}"
    assert not externos, f"Chamadas externas: {externos}"
    print(
        "Mapa Chromium: HTML offline e HTTP+CSP, 62 municípios, camadas, zoom, URL, celular e fallback sem JS conferidos."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--executavel", help="Chromium do sistema, opcional; padrão Playwright"
    )
    conferir(parser.parse_args().executavel)
