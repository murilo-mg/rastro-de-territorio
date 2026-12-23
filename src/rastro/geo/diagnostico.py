"""Relaciona focos do snapshot aos polígonos oficiais em lotes limitados."""

import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

import h3
import numpy as np
import pyarrow as pa
import pyproj
import shapely as s

from ..execucao import executar_snapshot
from ..leitor import PERFIS, ler_csv
from ..limites import LIMITE_SQLITE
from ..territorio import carregar_referencia
from .artefatos import (
    escritor,
    esquema_geo,
    finalizar,
    parquet_geo,
    publicar,
    verificar,
)
from .malha import TIPOS, verificar_malha, versoes

LOTE = 4096
NOMES = ("focos.parquet",)
TIPO = "diagnostico_espacial"
CAMPOS = [
    ("source_id", pa.string()),
    ("linha", pa.int64()),
    ("observado_em_utc", pa.string()),
    ("satelite", pa.string()),
    ("lat_original", pa.string()),
    ("lon_original", pa.string()),
    ("municipio_inpe", pa.string()),
    ("nome_inpe", pa.string()),
    ("municipio_espacial", pa.string()),
    ("candidatos", pa.list_(pa.string())),
    ("interiores", pa.list_(pa.string())),
    ("topologia", pa.string()),
    ("comparacao", pa.string()),
    ("h3_r6", pa.string()),
    ("geometry", pa.binary()),
]


class MotorEspacial:
    def __init__(self, codigos, poligonos):
        self.codigos = np.asarray(codigos)
        self.poligonos = np.asarray(poligonos)
        if (
            len(self.poligonos) != len(self.codigos)
            or not len(self.codigos)
            or len(set(self.codigos)) != len(self.codigos)
            or any(s.is_missing(self.poligonos))
            or any(s.is_empty(self.poligonos))
            or not np.all(np.isin(s.get_type_id(self.poligonos), [3, 6]))
            or not np.isfinite(s.get_coordinates(self.poligonos)).all()
            or not np.all(s.is_valid(self.poligonos))
        ):
            raise ValueError("Polígonos ou códigos inválidos")
        self.conhecidos = set(codigos)
        s.prepare(self.poligonos)
        self.tree = s.STRtree(self.poligonos)

    def classificar(self, pontos, origens):
        pontos = np.asarray(pontos)
        if (
            len(pontos) != len(origens)
            or not np.all(s.get_type_id(pontos) == 0)
            or any(s.is_empty(pontos))
            or not np.isfinite(s.get_coordinates(pontos)).all()
        ):
            raise ValueError("Pontos inválidos ou sem origem correspondente")
        pi, mi = self.tree.query(pontos)
        ok = s.covers(self.poligonos[mi], pontos[pi])
        pi, mi = pi[ok], mi[ok]
        estrito = s.contains(self.poligonos[mi], pontos[pi])
        grupos = [[] for _ in pontos]
        internos = [[] for _ in pontos]
        for i, j, dentro in zip(pi, mi, estrito):
            codigo = str(self.codigos[j])
            grupos[i].append(codigo)
            if dentro:
                internos[i].append(codigo)
        return [
            _classificar(origem, candidatos, interior, self.conhecidos)
            for origem, candidatos, interior in zip(origens, grupos, internos)
        ]


def _classificar(origem, candidatos, interiores, conhecidos):
    candidatos, interiores = sorted(candidatos), sorted(interiores)
    espacial = None
    if not candidatos:
        topologia, comparacao = "fora_da_malha", "nao_comparavel"
    elif not interiores:
        topologia, comparacao = "fronteira_exata", "ambiguo_fronteira"
    elif len(candidatos) != 1 or len(interiores) != 1:
        topologia, comparacao = "conflito_malha", "indeterminado_topologia"
    else:
        topologia, espacial = "interior_unico", interiores[0]
        if origem is None:
            comparacao = "origem_ausente"
        elif origem not in conhecidos:
            comparacao = "origem_nao_reconhecida"
        elif origem == espacial:
            comparacao = "correspondencia"
        else:
            comparacao = "divergencia"
    return {
        "municipio_espacial": espacial,
        "candidatos": candidatos,
        "interiores": interiores,
        "topologia": topologia,
        "comparacao": comparacao,
    }


def _motor(pasta):
    parquet = parquet_geo(Path(pasta) / "municipios.parquet", 4674, TIPOS)
    tabela = parquet.read(columns=["municipio_id", "geometry"], use_threads=False)
    return MotorEspacial(
        tabela["municipio_id"].to_pylist(),
        s.from_wkb(tabela["geometry"].to_numpy(zero_copy_only=False)),
    )


def _lote(focos, motor, transformar, para_wgs):
    lon = [float(r.foco.longitude) for r in focos]
    lat = [float(r.foco.latitude) for r in focos]
    x, y = transformar.transform(lon, lat, errcheck=True)
    wx, wy = para_wgs.transform(lon, lat, errcheck=True)
    pontos = s.points(x, y)
    if not np.isfinite(s.get_coordinates(pontos)).all():
        raise ValueError("Transformação CRS gerou coordenadas inválidas")
    classes = motor.classificar(pontos, [r.foco.municipio_id for r in focos])
    wkb = s.to_wkb(pontos, byte_order=1)
    return [
        {
            "source_id": r.foco.source_id,
            "linha": r.linha,
            "observado_em_utc": r.foco.observado_em.isoformat(),
            "satelite": r.foco.satelite,
            "lat_original": str(r.foco.latitude),
            "lon_original": str(r.foco.longitude),
            "municipio_inpe": r.foco.municipio_id,
            "nome_inpe": r.foco.municipio,
            **cl,
            "h3_r6": h3.latlng_to_cell(a, b, 6),
            "geometry": g,
        }
        for r, cl, a, b, g in zip(focos, classes, wy, wx, wkb)
    ]


def diagnosticar(snapshot, malha, saida, *, recorte, perfil, crs_origem):
    if crs_origem not in ("EPSG:4326", "EPSG:4674"):
        raise ValueError("Declare o CRS de origem: EPSG:4326 ou EPSG:4674")
    m = verificar_malha(malha)
    # Reexecuta a regra existente antes de criar o diagnóstico; duplicatas continuam erros.
    base = executar_snapshot(snapshot, perfil=perfil, recorte=recorte)
    motor = _motor(malha)
    pyproj.network.set_network_enabled(False)
    transformar = pyproj.Transformer.from_crs(crs_origem, 4674, always_xy=True)
    para_wgs = pyproj.Transformer.from_crs(crs_origem, 4326, always_xy=True)
    schema = esquema_geo(CAMPOS, 4674, ["Point"])
    categorias, topologias, resumo = Counter(), Counter(), Counter()
    total = 0
    with publicar(saida) as tmp:
        with escritor(tmp / "focos.parquet", schema) as writer:

            def gravar(lote):
                nonlocal total
                rows = _lote(lote, motor, transformar, para_wgs)
                writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                categorias.update(r["comparacao"] for r in rows)
                topologias.update(r["topologia"] for r in rows)
                total += len(rows)

            lote = []
            for r in ler_csv(
                Path(snapshot) / "original.csv",
                limites=PERFIS[perfil],
                recorte=recorte,
                sha256_esperado=base.snapshot_sha256,
                bytes_esperados=base.snapshot_bytes,
            ):
                resumo["lidas"] += 1
                resumo[
                    {
                        "selecionada": "selecionadas",
                        "rejeitada": "rejeitadas",
                        "fora_do_recorte": "fora_do_recorte",
                    }[r.categoria]
                ] += 1
                if r.categoria != "selecionada":
                    continue
                resumo["problemas_opcionais"] += len(r.problemas)
                lote.append(r)
                if len(lote) == LOTE:
                    gravar(lote)
                    lote.clear()
            if lote:
                gravar(lote)
        if total != base.ids_selecionados_unicos or any(
            resumo[k] != v for k, v in base.resumo.items()
        ):
            raise ValueError(
                "A reexecução espacial não corresponde à execução histórica"
            )
        return finalizar(
            tmp,
            TIPO,
            {
                "execucao_pai_sha256": base.execucao_sha256,
                "snapshot_sha256": base.snapshot_sha256,
                "snapshot_bytes": base.snapshot_bytes,
                "recorte": recorte.descricao,
                "perfil": perfil,
                "resumo_pai": base.resumo,
                "malha_sha256": m["sha256"],
                "edicao_malha": 2025,
                "crs_origem_declarado": crs_origem,
                "crs_origem_autenticado": False,
                "crs_destino": "EPSG:4674",
                "always_xy": True,
                "transformacao": transformar.description,
                "precisao_declarada_transformador_m": transformar.accuracy,
                "metodo": "STRtree + covers + contains; nenhuma tolerancia ou desempate",
                "ordem": "linha do CSV preservado",
                "h3_resolucao": 6,
                "h3_metodo": "agregacao_apenas",
                "total": total,
                "comparacao": dict(categorias),
                "topologia": dict(topologias),
                "versoes": {**versoes(), "h3": h3.__version__},
            },
            NOMES,
        )


def verificar_diagnostico(pasta):
    meta = verificar(pasta, TIPO, NOMES)
    d = meta["dados"]
    p = parquet_geo(Path(pasta) / "focos.parquet", 4674, ["Point"])
    if p.metadata.num_rows != d.get("total"):
        raise ValueError("Contagem de focos divergente")
    if not p.schema_arrow.remove_metadata().equals(pa.schema(CAMPOS)):
        raise ValueError("Esquema de diagnóstico divergente")
    categorias, topologias = Counter(), Counter()
    anterior = 0
    conhecidos = set(carregar_referencia().municipios)
    colunas = [
        "source_id",
        "linha",
        "municipio_inpe",
        "municipio_espacial",
        "candidatos",
        "interiores",
        "comparacao",
        "topologia",
        "h3_r6",
        "geometry",
    ]
    with tempfile.TemporaryDirectory(prefix="rastro-geo-ids-") as tmp:
        with sqlite3.connect(Path(tmp) / "ids.sqlite") as db:
            db.execute(f"PRAGMA max_page_count={LIMITE_SQLITE // 4096}")
            db.execute("PRAGMA cache_size=-8192")
            db.execute("CREATE TABLE ids (id TEXT PRIMARY KEY) WITHOUT ROWID")
            for batch in p.iter_batches(
                columns=colunas, batch_size=LOTE, use_threads=False
            ):
                pontos = s.from_wkb(batch.column(9).to_numpy(zero_copy_only=False))
                if (
                    not np.all(s.get_type_id(pontos) == 0)
                    or any(s.is_empty(pontos))
                    or not np.isfinite(s.get_coordinates(pontos)).all()
                ):
                    raise ValueError("Geometria de foco inválida")
                for r in batch.to_pylist():
                    if type(r["linha"]) is not int or r["linha"] <= anterior:
                        raise ValueError("Ordem de linhas original divergente")
                    if not isinstance(r["source_id"], str) or not r["source_id"]:
                        raise ValueError("Identidade de foco inválida")
                    try:
                        db.execute("INSERT INTO ids VALUES (?)", (r["source_id"],))
                    except sqlite3.IntegrityError as erro:
                        raise ValueError("Identidade de foco repetida") from erro
                    cand, inter = r["candidatos"], r["interiores"]
                    if (
                        not isinstance(cand, list)
                        or not isinstance(inter, list)
                        or not set(inter) <= set(cand) <= conhecidos
                        or cand != sorted(set(cand))
                        or inter != sorted(set(inter))
                    ):
                        raise ValueError("Candidatos espaciais incoerentes")
                    classe = _classificar(r["municipio_inpe"], cand, inter, conhecidos)
                    if any(r[k] != v for k, v in classe.items()):
                        raise ValueError("Classificação espacial incoerente")
                    if (
                        not h3.is_valid_cell(r["h3_r6"])
                        or h3.get_resolution(r["h3_r6"]) != 6
                    ):
                        raise ValueError("Célula H3 inválida")
                    anterior = r["linha"]
                    categorias[r["comparacao"]] += 1
                    topologias[r["topologia"]] += 1
    if (
        dict(categorias) != d.get("comparacao")
        or dict(topologias) != d.get("topologia")
        or d.get("resumo_pai", {}).get("selecionadas") != d["total"]
    ):
        raise ValueError("Somas de diagnóstico divergentes")
    return meta
