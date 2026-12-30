import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory

from rastro.sentinel import GRADE, calibrar, conferir, validar_grade


class Sentinel(unittest.TestCase):
    def test_offset_e_limites(self):
        self.assertEqual([calibrar(n) for n in (1000, 4000, 11000)], [0, 0.3, 1])
        for n in (0, 999, 11001, 65535, True, 3.2):
            self.assertIsNone(calibrar(n))

    def test_grade(self):
        src = SimpleNamespace(
            crs=SimpleNamespace(to_epsg=lambda: 32720),
            transform=GRADE,
            shape=(5490, 5490),
            dtypes=("uint16",),
            nodata=0,
        )
        validar_grade(src, "uint16")
        for campo, valor in [
            ("crs", None),
            ("transform", (20, 0, 399980, 0, -20, 9200020)),
            ("shape", (5490, 5489)),
            ("nodata", 1),
            ("dtypes", ("uint8",)),
        ]:
            with self.assertRaises(ValueError):
                validar_grade(SimpleNamespace(**(vars(src) | {campo: valor})), "uint16")

    def test_integridade(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "B12.tif"
            p.write_bytes(b"abc")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                conferir(p, {"bytes": 3, "sha256": "0" * 64})
            with self.assertRaisesRegex(ValueError, "Tamanho"):
                conferir(p, {"bytes": 4})

    def test_evidencias(self):
        base = Path(__file__).resolve().parents[1] / "docs/evidencias"
        dados = json.loads((base / "dia9.json").read_text())
        itens = json.loads((base / "cenas_dia9.json").read_text())
        self.assertEqual(len(dados), 3)
        for r in dados:
            self.assertEqual([r["antes"], r["depois"]], [c["id"] for c in itens])
            self.assertEqual(r["pares"], r["lado"] ** 2)
            self.assertEqual(r["fracao_valida"], r["pares_validos"] / r["pares"])
            self.assertTrue(0 < r["fracao_valida"] <= 1)

    def test_icone_e_compatibilidade_dia8(self):
        import base64
        import re
        from rastro.geo.conferencia import _headers, _index
        from rastro.historico import incluir_csp, incluir_link

        raiz = Path(__file__).resolve().parents[1] / "site"
        dados = [
            json.loads((raiz / arq).read_text())
            for arq in ("catalogo.json", "mapa.json")
        ]
        html = _index(*dados)
        self.assertEqual(incluir_link(html), (raiz / "index.html").read_bytes())
        self.assertEqual(incluir_csp(_headers()), (raiz / "_headers").read_text())
        self.assertIn("img-src data:", _headers())
        self.assertIn("connect-src 'none'", _headers())
        png = re.search(rb'href="data:image/png;base64,([^"]+)"', html)
        self.assertIsNotNone(png)
        self.assertEqual(
            base64.b64decode(png[1], validate=True)[:8], b"\x89PNG\r\n\x1a\n"
        )
        self.assertNotIn(b"data:image/png", _index(*dados, dia8=True))
        self.assertNotIn("img-src data:", _headers(dia8=True))
