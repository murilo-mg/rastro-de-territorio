"""Testes offline da camada opcional: nenhuma rede, malhas sintéticas."""

import csv
import hashlib
import importlib.util
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

GEO = all(
    importlib.util.find_spec(p)
    for p in ("numpy", "shapely", "pyarrow", "pyogrio", "pyproj", "h3", "duckdb")
)

if GEO:
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
    import shapely as s
    from pyogrio.raw import write

    from rastro.geo import malha
    from rastro.geo.artefatos import esquema_geo, parquet_geo
    from rastro.geo.consultas import consultar
    from rastro.geo.diagnostico import (
        MotorEspacial,
        diagnosticar,
        verificar_diagnostico,
    )
    from rastro.geo.distancias import calcular, verificar_distancias
    from rastro.leitor import CAMPOS
    from rastro.recorte import Recorte
    from rastro.snapshot import criar_snapshot
    from rastro.territorio import carregar_referencia


@unittest.skipUnless(GEO, "Camada opcional geo não instalada")
class Predicados(unittest.TestCase):
    def test_frente_aresta_vertice_fora_e_precisao(self):
        motor = MotorEspacial(["B", "A"], [s.box(1, 0, 2, 1), s.box(0, 0, 1, 1)])
        xs = [0.5, 1.5, 1, 1, 3, math.nextafter(1, 0), math.nextafter(1, 2)]
        ys = [0.5, 0.5, 0.5, 1, 0.5, 0.5, 0.5]
        got = motor.classificar(s.points(xs, ys), ["A", "A", "A", "A", "A", None, "C"])
        self.assertEqual(
            [x["comparacao"] for x in got],
            [
                "correspondencia",
                "divergencia",
                "ambiguo_fronteira",
                "ambiguo_fronteira",
                "nao_comparavel",
                "origem_ausente",
                "origem_nao_reconhecida",
            ],
        )
        self.assertEqual(got[2]["candidatos"], ["A", "B"])
        self.assertIsNone(got[2]["municipio_espacial"])
        self.assertEqual(got[4]["topologia"], "fora_da_malha")

    def test_ilhas_buracos_concavo_e_conflito(self):
        buraco = s.Polygon(
            [(0, 0), (3, 0), (3, 3), (0, 3)], holes=[[(1, 1), (2, 1), (2, 2), (1, 2)]]
        )
        ilhas = s.MultiPolygon([s.box(4, 0, 5, 1), s.box(6, 0, 7, 1)])
        concavo = s.Polygon([(8, 0), (10, 0), (10, 1), (9, 1), (9, 2), (8, 2)])
        motor = MotorEspacial(
            ["A", "B", "C", "D"], [buraco, ilhas, concavo, s.box(0, 0, 0.5, 0.5)]
        )
        got = motor.classificar(
            s.points(
                [(1.5, 1.5), (1, 1.5), (5.5, 0.5), (6.5, 0.5), (9.5, 1.5), (0.25, 0.25)]
            ),
            ["A"] * 6,
        )
        self.assertEqual(
            [r["topologia"] for r in got],
            [
                "fora_da_malha",
                "fronteira_exata",
                "fora_da_malha",
                "interior_unico",
                "fora_da_malha",
                "conflito_malha",
            ],
        )

    def test_oraculo_algebrico_grade_e_ordem(self):
        pts = [(x / 4, y / 4) for x in range(-4, 13) for y in range(-4, 9)]
        polys = [s.box(0, 0, 1, 1), s.box(1, 0, 2, 1)]
        a = MotorEspacial(["A", "B"], polys)
        b = MotorEspacial(["B", "A"], polys[::-1])
        r = a.classificar(s.points(pts), ["A"] * len(pts))
        self.assertEqual(r, b.classificar(s.points(pts), ["A"] * len(pts)))
        for (x, y), item in zip(pts, r):
            self.assertEqual(
                item["candidatos"],
                [
                    c
                    for l, h, c in ((0, 1, "A"), (1, 2, "B"))
                    if l <= x <= h and 0 <= y <= 1
                ],
            )
            self.assertEqual(
                item["interiores"],
                [
                    c
                    for l, h, c in ((0, 1, "A"), (1, 2, "B"))
                    if l < x < h and 0 < y < 1
                ],
            )

    def test_rejeita_poligono_invalido_e_pontos_nao_finitos(self):
        with self.assertRaises(ValueError):
            MotorEspacial(["A"], [s.Polygon([(0, 0), (1, 1), (0, 1), (1, 0)])])
        with self.assertRaises(ValueError):
            MotorEspacial(["A", "A"], [s.box(0, 0, 1, 1), s.box(1, 0, 2, 1)])
        motor = MotorEspacial(["A"], [s.box(0, 0, 1, 1)])
        with self.assertRaises(ValueError):
            motor.classificar([s.Point(float("nan"), 0)], ["A"])
        with self.assertRaises(ValueError):
            motor.classificar([s.Point(0, 0)], [])

    def test_erro_cobertura_e_crs(self):
        with self.assertRaises(ValueError):
            malha._topologia(
                [s.box(0, 0, 2, 1), s.box(1, 0, 3, 1)], [s.box(0, 0, 3, 1)]
            )
        with self.assertRaises(ValueError):
            malha._topologia([s.box(0, 0, 1, 1)], [s.box(0, 0, 2, 1)])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "errado.parquet"
            schema = esquema_geo([("geometry", pa.binary())], 4326, ["Point"])
            pq.write_table(
                pa.Table.from_pylist(
                    [{"geometry": s.to_wkb(s.Point(0, 0))}], schema=schema
                ),
                p,
            )
            with self.assertRaises(ValueError):
                parquet_geo(p, 4674, ["Point"])


@unittest.skipUnless(GEO, "Camada opcional geo não instalada")
class Integracao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.codigos = sorted(carregar_referencia().municipios)
        self.polys = [
            s.box(-61 + i * 0.25, -4, -61 + (i + 1) * 0.25, -3.75) for i in range(62)
        ]
        self.fontes = {}
        for nome, geometrias, campos, nomes in (
            (
                "AM_Municipios_2025.zip",
                self.polys,
                [self.codigos, ["municipio"] * 62, ["13"] * 62],
                ["CD_MUN", "NM_MUN", "CD_UF"],
            ),
            ("AM_UF_2025.zip", [s.coverage_union_all(self.polys)], [["13"]], ["CD_UF"]),
        ):
            shp = self.p / (Path(nome).stem + ".shp")
            write(
                shp,
                s.to_wkb(geometrias),
                [np.array(c, dtype=object) for c in campos],
                nomes,
                driver="ESRI Shapefile",
                geometry_type="Polygon",
                crs="EPSG:4674",
                encoding="UTF-8",
            )
            z = self.p / nome
            with ZipFile(z, "w") as f:
                for p in self.p.glob(shp.stem + ".*"):
                    if p.suffix in {".shp", ".shx", ".dbf", ".prj", ".cpg"}:
                        f.write(p, p.name)
            self.fontes[nome] = hashlib.sha256(z.read_bytes()).hexdigest()
        self.fonte_patch = patch.dict(malha.FONTES, self.fontes)
        self.fonte_patch.start()
        self.addCleanup(self.fonte_patch.stop)

    def criar_malha(self):
        self.m = self.p / "malha"
        return malha.preparar_malha(
            self.p / "AM_Municipios_2025.zip", self.p / "AM_UF_2025.zip", self.m
        )

    def snapshot(self, *, vazio=False, duplicado=False):
        csv_path = self.p / "focos.csv"
        pontos = (
            []
            if vazio
            else [
                ("a", -60.875, self.codigos[0]),
                ("b", -60.625, self.codigos[0]),
                ("c", -60.75, self.codigos[0]),
                ("d", -62, self.codigos[0]),
                ("e", -60.875, ""),
                ("f", -60.875, "1399999"),
            ]
        )
        if duplicado:
            pontos.append(pontos[0])
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CAMPOS)
            w.writeheader()
            for id_, lon, codigo in pontos:
                w.writerow(
                    dict.fromkeys(CAMPOS, "")
                    | {
                        "id": id_,
                        "lat": "-3.875",
                        "lon": str(lon),
                        "data_hora_gmt": "2025-08-01 00:00:00",
                        "satelite": "AQUA_M-T",
                        "municipio_id": codigo,
                        "estado_id": "13",
                    }
                )
        return criar_snapshot(
            csv_path, self.p / "snapshots", perfil="fixture", reserva_bytes=0
        ).diretorio

    def test_ponta_a_ponta_e_determinismo(self):
        m = self.criar_malha()
        self.assertEqual(malha.verificar_malha(self.m), m)
        snap = self.snapshot()
        d = self.p / "diag"
        meta = diagnosticar(
            snap, self.m, d, recorte=Recorte(), perfil="fixture", crs_origem="EPSG:4674"
        )
        self.assertEqual(meta["dados"]["total"], 6)
        self.assertFalse(meta["dados"]["crs_origem_autenticado"])
        self.assertEqual(verificar_diagnostico(d), meta)
        self.assertEqual(
            meta["dados"]["topologia"],
            {"interior_unico": 4, "fronteira_exata": 1, "fora_da_malha": 1},
        )
        d2 = self.p / "diag2"
        self.assertEqual(
            diagnosticar(
                snap,
                self.m,
                d2,
                recorte=Recorte(),
                perfil="fixture",
                crs_origem="EPSG:4674",
            ),
            meta,
        )
        q = consultar(d, "h3_r6")
        self.assertEqual(sum(k["total"] for k in q["grupos"]), 6)
        with self.assertRaises(ValueError):
            consultar(d, "comparacao; DROP TABLE x")
        dist = self.p / "dist"
        md = calcular(self.m, d, dist)
        self.assertEqual(verificar_distancias(dist), md)
        self.assertEqual(md["dados"]["total"], 6)
        with self.assertRaises(ValueError):
            diagnosticar(
                snap,
                self.m,
                d,
                recorte=Recorte(),
                perfil="fixture",
                crs_origem="EPSG:4674",
            )
        # Edição externa nunca passa na verificação dos bytes.
        with (d / "focos.parquet").open("ab") as f:
            f.write(b"x")
        with self.assertRaises(ValueError):
            verificar_diagnostico(d)

    def _portal_mapa(self, *, vazio=False):
        from rastro.execucao import executar_snapshot
        from rastro.exportacao import exportar_resultado
        from rastro.portal import gerar_portal

        self.criar_malha()
        snap = self.snapshot(vazio=vazio)
        e = executar_snapshot(snap, recorte=Recorte(), perfil="fixture")
        resultado, _ = exportar_resultado(e, self.p / "resultados")
        gerar_portal([resultado], self.p / "portal")
        d = self.p / "diag"
        diagnosticar(
            snap, self.m, d, recorte=Recorte(), perfil="fixture", crs_origem="EPSG:4674"
        )
        dist = self.p / "dist"
        calcular(self.m, d, dist)
        return self.p / "portal", d, dist

    def test_publicacao_mapa_conserva_origens_e_agregados(self):
        import json
        from rastro.geo.publicacao import publicar_mapa, verificar_mapa

        base, diag, dist = self._portal_mapa()
        destino = self.p / "publicacao"
        meta = publicar_mapa(
            base, self.m, destino, diagnosticos=[diag], distancias=[dist]
        )
        self.assertEqual(verificar_mapa(destino), meta)
        self.assertFalse((base / "mapa.html").exists())
        self.assertEqual(
            (base / "catalogo.json").read_bytes(),
            (destino / "catalogo.json").read_bytes(),
        )
        dados = json.loads((destino / "mapa.json").read_bytes())
        self.assertEqual(len(dados["municipios"]), 62)
        p = dados["periodos"][0]
        self.assertEqual(p["total"], 6)
        self.assertEqual(p["sem_codigo_reconhecido"], 2)
        self.assertEqual(p["diagnostico"]["sem_atribuicao"], 2)
        self.assertEqual(sum(n for _, n in p["diagnostico"]["h3"]), 6)
        self.assertEqual(
            p["diagnostico"]["pares_divergentes"],
            [[self.codigos[0], self.codigos[1], 1]],
        )
        self.assertTrue(p["diagnostico"]["distancias"])
        self.assertNotIn("source_id", (destino / "mapa.json").read_text())
        self.assertIn("mapa.html", (destino / "index.html").read_text())
        with self.assertRaises(ValueError):
            publicar_mapa(base, self.m, destino, diagnosticos=[diag])
        (destino / "mapa.json").write_text("{}")
        with self.assertRaises(ValueError):
            verificar_mapa(destino)

    def test_mapa_sem_diagnostico_e_zero(self):
        import json
        from rastro.geo.publicacao import publicar_mapa, verificar_mapa

        base, diag, dist = self._portal_mapa(vazio=True)
        out = self.p / "sem-diagnostico"
        publicar_mapa(base, self.m, out)
        self.assertIsNone(
            json.loads((out / "mapa.json").read_bytes())["periodos"][0]["diagnostico"]
        )
        out2 = self.p / "com-diagnostico"
        publicar_mapa(base, self.m, out2, diagnosticos=[diag], distancias=[dist])
        verificar_mapa(out2)
        p = json.loads((out2 / "mapa.json").read_bytes())["periodos"][0]
        self.assertEqual(p["total"], 0)
        self.assertEqual(p["diagnostico"]["h3"], [])
        self.assertIsNone(p["diagnostico"]["distancias"]["mediana_divergencias_m"])

    def test_mapa_recusa_diagnostico_duplicado_distancia_sem_pai_e_catalogo_alterado(
        self,
    ):
        import json
        from rastro.geo.publicacao import publicar_mapa
        from rastro.portal import _pagina

        base, diag, dist = self._portal_mapa()
        out = self.p / "publicacao"
        for args in ({"diagnosticos": [diag, diag]}, {"distancias": [dist]}):
            with self.assertRaises(ValueError):
                publicar_mapa(base, self.m, out, **args)
            self.assertFalse(out.exists())
        inesperado = base / "cadernos" / "original.csv"
        inesperado.write_text("arquivo privado inesperado")
        with self.assertRaises(ValueError):
            publicar_mapa(base, self.m, out)
        self.assertFalse(out.exists())
        inesperado.unlink()
        c = json.loads((base / "catalogo.json").read_bytes())
        c["resultados"][0]["deteccoes"] += 1
        (base / "catalogo.json").write_text(json.dumps(c))
        (base / "index.html").write_bytes(_pagina(c))
        with self.assertRaises(ValueError):
            publicar_mapa(base, self.m, out)
        self.assertFalse(out.exists())

    def test_mapa_recusa_matriz_diaria_adulterada(self):
        import json
        from rastro.geo.publicacao import publicar_mapa
        from rastro.portal import _pagina

        base, _, _ = self._portal_mapa()
        c = json.loads((base / "catalogo.json").read_bytes())
        c["resultados"][0]["municipios_diarios"][0]["valores"][0] += 1
        (base / "catalogo.json").write_text(json.dumps(c))
        (base / "index.html").write_bytes(_pagina(c))
        out = self.p / "publicacao"
        with self.assertRaisesRegex(ValueError, "execução verificada"):
            publicar_mapa(base, self.m, out)
        self.assertFalse(out.exists())

    def test_hash_zip_errado_e_cleanup(self):
        (self.p / "AM_Municipios_2025.zip").write_bytes(b"adulterado")
        with self.assertRaises(ValueError):
            self.criar_malha()
        self.assertFalse(self.m.exists())
        self.assertFalse(list(self.p.glob(".geo-*")))

    def test_duplicata_nao_publica(self):
        self.criar_malha()
        d = self.p / "diag"
        with self.assertRaises(ValueError):
            diagnosticar(
                self.snapshot(duplicado=True),
                self.m,
                d,
                recorte=Recorte(),
                perfil="fixture",
                crs_origem="EPSG:4674",
            )
        self.assertFalse(d.exists())

    def test_zero_focos(self):
        self.criar_malha()
        d = self.p / "diag"
        meta = diagnosticar(
            self.snapshot(vazio=True),
            self.m,
            d,
            recorte=Recorte(),
            perfil="fixture",
            crs_origem="EPSG:4674",
        )
        self.assertEqual(meta["dados"]["total"], 0)
        self.assertEqual(consultar(d, "comparacao")["grupos"], [])
        out = self.p / "dist"
        self.assertEqual(calcular(self.m, d, out)["dados"]["total"], 0)
        self.assertEqual(verificar_distancias(out)["dados"]["total"], 0)


if GEO and importlib.util.find_spec("hypothesis"):
    from hypothesis import given, settings
    from hypothesis import strategies as st

    class Propriedades(unittest.TestCase):
        @settings(max_examples=200, derandomize=True, deadline=None)
        @given(st.integers(-16, 48), st.integers(-16, 32))
        def test_oraculo(self, x, y):
            x, y = x / 16, y / 16
            motor = MotorEspacial(["A", "B"], [s.box(0, 0, 1, 1), s.box(1, 0, 2, 1)])
            r = motor.classificar([s.Point(x, y)], ["A"])[0]
            self.assertEqual(
                r["candidatos"],
                [
                    c
                    for a, b, c in [(0, 1, "A"), (1, 2, "B")]
                    if a <= x <= b and 0 <= y <= 1
                ],
            )
            self.assertEqual(
                r["interiores"],
                [
                    c
                    for a, b, c in [(0, 1, "A"), (1, 2, "B")]
                    if a < x < b and 0 < y < 1
                ],
            )


@unittest.skipUnless(GEO, "Camada opcional geo não instalada")
class PublicacaoHistorica(unittest.TestCase):
    def test_mapa_publicado_preserva_o_catalogo(self):
        import json
        from rastro.geo.publicacao import verificar_mapa

        raiz = Path(__file__).resolve().parent.parent
        verificar_mapa(raiz / "site")
        dados = json.loads((raiz / "site/mapa.json").read_bytes())
        evidencia = json.loads((raiz / "docs/evidencias/dia3.json").read_bytes())
        por_mes = {m["mes"]: m for m in evidencia["meses"]}
        self.assertEqual(len(dados["municipios"]), 62)
        self.assertEqual(len(dados["periodos"]), 16)
        for p in dados["periodos"]:
            e = por_mes[p["mes"]]
            self.assertEqual(p["total"], e["total"])
            self.assertEqual(p["diagnostico"]["sha256"], e["diagnostico_sha256"])
            self.assertEqual(
                p["diagnostico"]["distancias"]["sha256"], e["distancias_sha256"]
            )
            self.assertEqual(p["diagnostico"]["comparacao"], e["comparacao"])
