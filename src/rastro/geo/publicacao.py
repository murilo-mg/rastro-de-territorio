"""Publicação cartográfica offline, vinculada a resultados e diagnósticos verificados."""

import math
import re
from collections import Counter
from pathlib import Path

import h3
import numpy as np
import pyarrow.parquet as pq
import pyproj
import shapely as s

from ..portal import LIMITE_PORTAL
from ..resultado import _ler_regular
from .conferencia import (
    LIMITE_MAPA, _catalogo, _hash, _headers, _index, _regular, _natural, conferir_conteudo,
)
from .artefatos import canonico, identidade, parquet_geo, publicar
from .diagnostico import LOTE, verificar_diagnostico
from .distancias import RADIOS, verificar_distancias
from .malha import FONTES, TIPOS, verificar_malha
from .mapa_html import renderizar

LIMITE_CELULAS = 60_000
TOLERANCIA_M = 750
LIMITE_DIFERENCA = 0.03


def _diagnosticos(diretorios, distancias, meses, meta_malha, ref):
    """Agrega sem divulgar IDs, linhas, coordenadas ou timestamps individuais."""
    por_mes = {}
    por_sha = {}
    for pasta in diretorios:
        pasta = Path(pasta)
        meta = verificar_diagnostico(pasta)
        d = meta["dados"]
        mes = d["recorte"]["inicio_inclusive"][:7]
        if mes not in meses or mes in por_mes:
            raise ValueError("Diagnóstico sem mês único no portal")
        r, e = meses[mes]
        if (
            d["execucao_pai_sha256"] != e.execucao_sha256
            or d["snapshot_sha256"] != e.snapshot_sha256
            or d["snapshot_bytes"] != e.snapshot_bytes
            or d["recorte"] != r["recorte"]
            or d["total"] != r["deteccoes"]
            or d["malha_sha256"] != meta_malha["sha256"]
            or d["h3_resolucao"] != 6
        ):
            raise ValueError("Diagnóstico não corresponde à malha/execução publicada")
        p = parquet_geo(pasta / "focos.parquet", 4674, ["Point"])
        h3s, espaciais, pares, origens = Counter(), Counter(), Counter(), Counter()
        for batch in p.iter_batches(
            columns=["municipio_inpe", "municipio_espacial", "comparacao", "h3_r6"],
            batch_size=LOTE,
            use_threads=False,
        ):
            for row in batch.to_pylist():
                h3s[row["h3_r6"]] += 1
                origens[row["municipio_inpe"]] += 1
                if row["municipio_espacial"] is not None:
                    espaciais[row["municipio_espacial"]] += 1
                if row["comparacao"] == "divergencia":
                    pares[(row["municipio_inpe"], row["municipio_espacial"])] += 1
                if len(h3s) > LIMITE_CELULAS:
                    raise ValueError("Quantidade de células H3 excede o orçamento")
        if (
            origens != Counter({g["codigo"]: g["deteccoes"] for g in r["municipios"]})
            or sum(h3s.values()) != d["total"]
            or not set(espaciais) <= set(ref)
            or sum(pares.values()) != d["comparacao"].get("divergencia", 0)
        ):
            raise ValueError("Agregação espacial não conserva os focos")
        dados = {
            "sha256": meta["sha256"],
            "crs_origem_declarado": d["crs_origem_declarado"],
            "comparacao": d["comparacao"],
            "topologia": d["topologia"],
            "espaciais": dict(sorted(espaciais.items())),
            "sem_atribuicao": d["total"] - sum(espaciais.values()),
            "h3": [[k, v] for k, v in sorted(h3s.items())],
            "pares_divergentes": [[a, b, v] for (a, b), v in sorted(pares.items())],
            "distancias": None,
        }
        por_mes[mes] = dados
        por_sha[meta["sha256"]] = (pasta, dados)
    for pasta in distancias:
        pasta = Path(pasta)
        meta = verificar_distancias(pasta)
        d = meta["dados"]
        if (
            d["diagnostico_sha256"] not in por_sha
            or d["malha_sha256"] != meta_malha["sha256"]
        ):
            raise ValueError("Distâncias sem diagnóstico e malha correspondentes")
        diagnostico, dados = por_sha[d["diagnostico_sha256"]]
        if dados["distancias"] is not None:
            raise ValueError("Distâncias duplicadas")
        focos = pq.ParquetFile(diagnostico / "focos.parquet")
        dist = pq.ParquetFile(pasta / "distancias.parquet")

        # Lotes alinhados por chave, independentemente dos row groups.
        def linhas(p, colunas):
            for b in p.iter_batches(
                columns=colunas, batch_size=LOTE, use_threads=False
            ):
                yield from b.to_pylist()

        cenarios = {str(raio): Counter() for raio in RADIOS}
        divergencias = []
        for f, v in zip(
            linhas(focos, ["source_id", "linha", "comparacao"]),
            linhas(dist, ["source_id", "linha", "dist_divisa_m_epsg5880"]),
            strict=True,
        ):
            if (f["source_id"], f["linha"]) != (v["source_id"], v["linha"]):
                raise ValueError("Chaves das distâncias divergem do diagnóstico")
            valor = v["dist_divisa_m_epsg5880"]
            for raio in RADIOS:
                if valor <= raio:
                    cenarios[str(raio)][f["comparacao"]] += 1
            if f["comparacao"] == "divergencia":
                divergencias.append(valor)
        if {k: dict(v) for k, v in cenarios.items()} != d["raios_exploratorios_m"]:
            raise ValueError("Cenários de distância divergentes")
        dados["distancias"] = {
            "sha256": meta["sha256"],
            "metodo": "Distância mínima planar à divisa, EPSG:5880; não é erro posicional",
            "ate_m": {k: v.get("divergencia", 0) for k, v in cenarios.items()},
            "mediana_divergencias_m": round(float(np.median(divergencias)), 1)
            if divergencias
            else None,
            "maxima_divergencias_m": round(max(divergencias), 1)
            if divergencias
            else None,
        }
    return por_mes


def _simplificar_municipios(malha, ref):
    """Simplifica apenas a visualização; PIP e distâncias usam a malha original."""
    p = parquet_geo(Path(malha) / "municipios.parquet", 4674, TIPOS)
    tab = p.read(columns=["municipio_id", "nome", "geometry"], use_threads=False)
    codigos = tab["municipio_id"].to_pylist()
    if codigos != sorted(ref) or tab["nome"].to_pylist() != [ref[c] for c in codigos]:
        raise ValueError("Códigos ou nomes da malha divergem da DTB")
    pyproj.network.set_network_enabled(False)
    proj = pyproj.Transformer.from_crs(4674, 5880, always_xy=True)
    originais = s.transform(
        s.from_wkb(tab["geometry"].to_numpy(zero_copy_only=False)),
        lambda x, y: proj.transform(x, y, errcheck=True),
        interleaved=False,
    )
    if not s.coverage_is_valid(originais) or not np.all(s.is_valid(originais)):
        raise ValueError("Cobertura projetada inválida")
    simplificados = s.coverage_simplify(originais, TOLERANCIA_M)
    if (
        not s.coverage_is_valid(simplificados)
        or not np.all(s.is_valid(simplificados))
        or np.any(s.is_empty(simplificados))
    ):
        raise ValueError("Simplificação inválida")
    diferencas = s.area(s.symmetric_difference(originais, simplificados)) / s.area(
        originais
    )
    if not np.isfinite(diferencas).all() or max(diferencas) > LIMITE_DIFERENCA:
        raise ValueError("Simplificação ultrapassa orçamento de diferença de área")
    return codigos, originais, simplificados, diferencas


def _geometria(malha, ref, celulas):
    codigos, originais, simplificados, diferencas = _simplificar_municipios(malha, ref)
    wgs = pyproj.Transformer.from_crs(4326, 5880, always_xy=True)
    hexagonos = {}
    for c in sorted(celulas):
        pts = h3.cell_to_boundary(c)  # lat/lon
        x, y = wgs.transform([v[1] for v in pts], [v[0] for v in pts], errcheck=True)
        hexagonos[c] = s.Polygon(np.column_stack((x, y)))
    xmin, ymin, xmax, ymax = s.total_bounds(simplificados)
    if hexagonos:
        a, b, c, d = s.total_bounds(list(hexagonos.values()))
        xmin, ymin, xmax, ymax = min(xmin, a), min(ymin, b), max(xmax, c), max(ymax, d)
    escala = 940 / max(xmax - xmin, ymax - ymin)
    largura, altura = (
        round((xmax - xmin) * escala + 60, 1),
        round((ymax - ymin) * escala + 60, 1),
    )

    def xy(x, y):
        return [round(30 + (x - xmin) * escala, 2), round(30 + (ymax - y) * escala, 2)]

    def caminho(geo):
        partes = []
        for pol in s.get_parts(geo):
            for anel in [pol.exterior, *pol.interiors]:
                pontos = [xy(x, y) for x, y in anel.coords]
                partes.append(
                    "M" + " ".join(f"{x:g},{y:g}" for x, y in pontos[:-1]) + "Z"
                )
        return "".join(partes)

    def figura(geo):
        ponto = geo.representative_point()
        a, b, c, d = geo.bounds
        x1, y1 = xy(a, d)
        x2, y2 = xy(c, b)
        return {
            "path": caminho(geo),
            "centro": xy(ponto.x, ponto.y),
            "bounds": [x1, y1, x2, y2],
        }

    return {
        "viewbox": [0, 0, largura, altura],
        "municipios": {
            c: {"nome": ref[c], **figura(g)} for c, g in zip(codigos, simplificados)
        },
        "celulas": {c: figura(g) for c, g in hexagonos.items()},
        "qualidade": {
            "crs_projecao": "EPSG:5880",
            "tolerancia_m": TOLERANCIA_M,
            "vertices_original": int(sum(s.get_num_coordinates(originais))),
            "vertices_mapa": int(sum(s.get_num_coordinates(simplificados))),
            "max_diferenca_simetrica_relativa": float(max(diferencas)),
            "cobertura_valida": True,
            "escala_m_por_unidade": 1 / escala,
            "origem_projetada": [float(xmin - 30 / escala), float(ymax + 30 / escala)],
            "versao_shapely": s.__version__,
            "versao_geos": s.geos_version_string,
            "versao_pyproj": pyproj.__version__,
            "versao_h3": h3.__version__,
        },
    }


def _dados(portal, malha, diagnosticos, distancias):
    catalogo, meses, ref = _catalogo(portal)
    meta = verificar_malha(malha)
    diag = _diagnosticos(diagnosticos, distancias, meses, meta, ref)
    celulas = {c for d in diag.values() for c, _ in d["h3"]}
    if len(celulas) > LIMITE_CELULAS:
        raise ValueError("Quantidade total de células H3 excede o orçamento")
    geo = _geometria(malha, ref, celulas)
    periodos = []
    for mes, (r, _) in meses.items():
        grupos = {g["codigo"]: g["deteccoes"] for g in r["municipios"]}
        contagens = {c: grupos.get(c, 0) for c in ref}
        periodos.append(
            {
                "mes": mes,
                "execucao_sha256": r["execucao_sha256"],
                "snapshot_sha256": r["snapshot_sha256"],
                "total": r["deteccoes"],
                "sintetico": r["sintetico"],
                "inpe": contagens,
                "sem_codigo_reconhecido": r["deteccoes"] - sum(contagens.values()),
                "diagnostico": diag.get(mes),
            }
        )
    dados = {
        "versao": 1,
        "catalogo_sha256": _hash(_regular(portal, "catalogo.json", LIMITE_PORTAL)),
        "malha_sha256": meta["sha256"],
        "malha_fontes": {
            k: v["sha256"] for k, v in meta["arquivos"].items() if k.endswith(".zip")
        },
        "edicao_malha": 2025,
        "h3_resolucao": 6,
        "periodos": periodos,
        **geo,
    }
    return catalogo, dados


def _copiar_portal(origem, destino):
    # A publicação de base é local, só arquivos regulares, com limite cumulativo.
    total = 0
    for p in sorted(Path(origem).rglob("*")):
        if p.is_symlink():
            raise ValueError("Links não permitidos no portal")
        relativo = p.relative_to(origem)
        if relativo.parts[0] not in {
            "index.html",
            "_headers",
            "catalogo.json",
            "resumo_mensal.csv",
            "cadernos",
            "resultados",
        }:
            raise ValueError("Arquivo inesperado no portal")
        if p.is_dir():
            if not (
                relativo.parts[0] in {"cadernos", "resultados"}
                and len(relativo.parts) <= 2
            ):
                raise ValueError("Diretório inesperado no portal")
            (destino / relativo).mkdir(exist_ok=True)
            continue
        bruto = _ler_regular(p, 25 * 1024**2)
        total += len(bruto)
        if total > LIMITE_PORTAL:
            raise ValueError("Portal excede o orçamento")
        (destino / relativo).write_bytes(bruto)
    return total


def publicar_mapa(portal, malha, saida, *, diagnosticos=(), distancias=()):
    portal, saida = Path(portal), Path(saida)
    if saida.resolve().is_relative_to(portal.resolve()):
        raise ValueError("Destino deve ficar fora do portal original")
    catalogo, dados = _dados(portal, malha, diagnosticos, distancias)
    bruto = canonico(dados) + b"\n"
    pagina = renderizar(dados)
    if max(len(bruto), len(pagina)) > LIMITE_MAPA:
        raise ValueError("Mapa excede o orçamento de 8 MiB por artefato")
    corpo = {
        "versao": 1,
        "tipo": "publicacao_cartografica",
        "catalogo_sha256": dados["catalogo_sha256"],
        "malha_sha256": dados["malha_sha256"],
        "arquivos": {
            "mapa.json": {"sha256": _hash(bruto), "bytes": len(bruto)},
            "mapa.html": {"sha256": _hash(pagina), "bytes": len(pagina)},
        },
    }
    meta = {**corpo, "sha256": identidade(corpo)}
    with publicar(saida) as tmp:
        total = _copiar_portal(portal, tmp)
        index = _index(catalogo, dados)
        headers = _headers().encode()
        manifesto = canonico(meta) + b"\n"
        total += len(index) + len(headers) - (tmp / "index.html").stat().st_size - (tmp / "_headers").stat().st_size
        if total + len(bruto) + len(pagina) + len(manifesto) > LIMITE_PORTAL:
            raise ValueError("Portal e mapa excedem o orçamento de publicação")
        (tmp / "mapa.json").write_bytes(bruto)
        (tmp / "mapa.html").write_bytes(pagina)
        (tmp / "mapa-manifesto.json").write_bytes(manifesto)
        (tmp / "index.html").write_bytes(index)
        (tmp / "_headers").write_bytes(headers)
        verificar_mapa(tmp)
    return meta


def _numero(n):
    return type(n) in (int, float) and math.isfinite(n)


def _validar_geometria(dados):
    q = dados["qualidade"]
    viewbox = dados["viewbox"]
    if (
        len(viewbox) != 4
        or not all(_numero(x) for x in viewbox)
        or viewbox[:2] != [0, 0]
        or not all(0 < x <= 1000 for x in viewbox[2:])
        or dados["edicao_malha"] != 2025
        or dados["h3_resolucao"] != 6
        or dados["malha_fontes"] != FONTES
        or len(dados["celulas"]) > LIMITE_CELULAS
        or q["cobertura_valida"] is not True
        or q["crs_projecao"] != "EPSG:5880"
        or q["tolerancia_m"] != TOLERANCIA_M
        or not _numero(q["escala_m_por_unidade"])
        or q["escala_m_por_unidade"] <= 0
        or not _natural(q["vertices_original"])
        or not _natural(q["vertices_mapa"])
        or not 0 < q["vertices_mapa"] <= q["vertices_original"]
        or not _numero(q["max_diferenca_simetrica_relativa"])
        or not 0 <= q["max_diferenca_simetrica_relativa"] <= LIMITE_DIFERENCA
    ):
        raise ValueError("Metadados de geometria pública inválidos")
    origem = q.get("origem_projetada")
    if origem is not None and (
        not isinstance(origem, list) or len(origem) != 2
        or not all(_numero(v) for v in origem)
    ):
        raise ValueError("Origem projetada inválida")
    for c in dados["celulas"]:
        if not h3.is_valid_cell(c) or h3.get_resolution(c) != 6:
            raise ValueError("Célula pública inválida")
    for g in (*dados["municipios"].values(), *dados["celulas"].values()):
        if (
            set(g)
            not in ({"path", "centro", "bounds"}, {"nome", "path", "centro", "bounds"})
            or not isinstance(g["path"], str)
            or not re.fullmatch(r"M[0-9MZe+., -]+Z", g["path"])
            or len(g["centro"]) != 2
            or len(g["bounds"]) != 4
            or not all(_numero(x) for x in g["centro"] + g["bounds"])
        ):
            raise ValueError("Geometria pública inválida")


def verificar_mapa(portal):
    meta, dados = conferir_conteudo(portal)
    _validar_geometria(dados)
    return meta
