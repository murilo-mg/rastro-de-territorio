"""Conferência de dados, animação, acessibilidade e rede da publicação histórica."""

import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright, expect

SITE = Path(__file__).resolve().parents[1] / "site"


def conferir(executavel=None, screenshot=None):
    csp = next(
        l.split(": ", 1)[1]
        for l in (SITE / "_headers").read_text().splitlines()
        if "Content-Security-Policy:" in l
    )
    erros, externos = [], []

    class Handler(SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Content-Security-Policy", csp)
            super().end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(SITE))
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    http = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=executavel)
            for base, largura in ((SITE.as_uri() + "/", 390), (http, 1440)):
                page = browser.new_page(
                    viewport={"width": largura, "height": 1050}, reduced_motion="reduce"
                )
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
                page.goto(base + "index.html")
                page.get_by_role("link", name="Histórico", exact=True).click()
                assert page.locator("#valor").inner_text() == "4.545"
                assert page.locator("#mapa path.limite").count() == 62
                assert page.locator("#grafico .hit").count() == 42
                assert page.locator("#municipio option").count() == 63
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                page.locator("#ano").select_option("1998")
                assert page.locator("#valor").inner_text() == "941"
                assert "7/12" in page.locator("#cobertura").inner_text()
                page.locator("#frequencia").select_option("mensal")
                assert page.locator("#valor").inner_text() == "—"
                assert page.locator("#grafico .lacuna").count() == 5
                page.locator("#mes").select_option("6")
                assert page.locator("#valor").inner_text() != "—"
                page.locator("#mapa path.limite").first.focus()
                page.keyboard.press("Enter")
                assert page.locator("#mapa path.selecionado").count() == 1
                assert page.locator("#municipio").input_value() != "0"
                page.locator("#municipio").select_option("0")
                page.locator("#mes").select_option("11")
                page.locator("#play").click()
                expect(page.locator("#mes")).to_have_value("12")
                expect(page.locator("#play")).to_have_attribute("aria-pressed", "false")
                page.locator("#frequencia").select_option("anual")
                page.locator("#fonte").select_option("mapbiomas")
                page.locator("#ano").select_option("1985")
                assert page.locator("#valor").inner_text() == "109.216,8"
                page.locator("#play").click()
                expect(page.locator("#ano")).to_have_value("1986")
                page.locator("#play").click()
                assert page.locator("#mapa-periodo").inner_text() == "1986"
                page.locator("#ano").select_option("2026")
                assert page.locator("#valor").inner_text() == "—"
                page.locator("#frequencia").select_option("mensal")
                assert page.locator("#play").is_disabled()
                page.locator("#ano").select_option("2024")
                assert page.locator("#play").is_enabled()
                assert page.locator("#grafico .hit").count() == 12
                page.locator("#grafico .hit").nth(6).focus()
                page.keyboard.press("Enter")
                assert page.locator("#mes").input_value() == "7"
                assert "JUL 2024" == page.locator("#mapa-periodo").inner_text()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                assert page.evaluate("document.getAnimations().length === 0")
                if largura == 1440:
                    page.locator("#frequencia").select_option("anual")
                    page.emulate_media(reduced_motion="no-preference")
                    page.locator("#ano").select_option("2023")
                    page.locator("#ano").select_option("2024")
                    assert page.evaluate("document.getAnimations().length > 0")
                    page.wait_for_timeout(800)
                    page.evaluate("window.scrollTo(0,0)")
                    if screenshot:
                        page.screenshot(path=screenshot, full_page=True)
                page.close()
            page = browser.new_page(java_script_enabled=False)
            page.goto(http + "historico/index.html")
            assert page.locator("noscript").is_visible()
            assert page.get_by_role("link", name="CSV · INPE").is_visible()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    assert not erros, f"JavaScript/CSP: {erros}"
    assert not externos, f"Rede externa: {externos}"
    print(
        "Histórico Chromium OK: 62 municípios, 42 anos, troca INPE/MapBiomas, lacunas, teclado, animação anual e mensal, mobile, offline, HTTP+CSP."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--executavel")
    parser.add_argument("--screenshot")
    args = parser.parse_args()
    conferir(args.executavel, args.screenshot)
