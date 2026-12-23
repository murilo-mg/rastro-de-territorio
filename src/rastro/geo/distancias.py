"""Distância planar auxiliar, executada separadamente para poupar memória."""

from collections import Counter
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyproj
import shapely as s

from .artefatos import escritor, finalizar, parquet_geo, publicar, verificar
from .diagnostico import LOTE, verificar_diagnostico
from .malha import verificar_malha, versoes

TIPO = "distancias_auxiliares"
NOMES = ("distancias.parquet",)
RADIOS = (250, 500, 1000, 2000, 3000)
SCHEMA = pa.schema(
    [
        ("source_id", pa.string()),
        ("linha", pa.int64()),
        ("dist_divisa_m_epsg5880", pa.float64()),
    ]
)


def calcular(malha, diagnostico, saida):
    m, d = verificar_malha(malha), verificar_diagnostico(diagnostico)
    if d["dados"]["malha_sha256"] != m["sha256"]:
        raise ValueError("Diagnóstico e malha não correspondem")
    p = parquet_geo(Path(malha) / "bordas.parquet", 5880, ["LineString"])
    partes = s.from_wkb(
        p.read(columns=["geometry"], use_threads=False)["geometry"].to_numpy(
            zero_copy_only=False
        )
    )
    if (
        not len(partes)
        or any(s.is_missing(partes))
        or any(s.is_empty(partes))
        or not np.all(s.get_type_id(partes) == 1)
        or not np.isfinite(s.get_coordinates(partes)).all()
    ):
        raise ValueError("Fragmentos de fronteira inválidos")
    tree = s.STRtree(partes)
    transform = pyproj.Transformer.from_crs(4674, 5880, always_xy=True)
    p = parquet_geo(Path(diagnostico) / "focos.parquet", 4674, ["Point"])
    cenarios = {r: Counter() for r in RADIOS}
    total = 0
    with publicar(saida) as tmp:
        with escritor(tmp / "distancias.parquet", SCHEMA) as writer:
            for batch in p.iter_batches(
                columns=["source_id", "linha", "comparacao", "geometry"],
                batch_size=LOTE,
                use_threads=False,
            ):
                pontos = s.from_wkb(batch.column(3).to_numpy(zero_copy_only=False))
                xy = s.get_coordinates(pontos)
                if len(xy) != len(pontos):
                    raise ValueError("Geometria de ponto inválida")
                x, y = transform.transform(xy[:, 0], xy[:, 1], errcheck=True)
                ix, dist = tree.query_nearest(
                    s.points(x, y), all_matches=False, return_distance=True
                )
                if (
                    len(ix[0]) != len(pontos)
                    or not np.isfinite(dist).all()
                    or np.any(dist < 0)
                ):
                    raise ValueError("Distância de fronteira inválida")
                valores = np.empty(len(pontos))
                valores[ix[0]] = dist
                for raio in RADIOS:
                    for i in np.flatnonzero(valores <= raio):
                        cenarios[raio][batch.column(2)[int(i)].as_py()] += 1
                writer.write_table(
                    pa.Table.from_arrays(
                        [batch.column(0), batch.column(1), pa.array(valores)],
                        schema=SCHEMA,
                    )
                )
                total += len(pontos)
        if total != d["dados"]["total"]:
            raise ValueError("Contagem de distâncias divergente")
        return finalizar(
            tmp,
            TIPO,
            {
                "malha_sha256": m["sha256"],
                "diagnostico_sha256": d["sha256"],
                "total": total,
                "metodo": "minimo planar entre ponto e segmentos projetados em EPSG:5880",
                "crs_metrico": "EPSG:5880",
                "aproximacao": True,
                "raios_exploratorios_m": {str(r): dict(c) for r, c in cenarios.items()},
                "versoes": versoes(),
            },
            NOMES,
        )


def verificar_distancias(pasta):
    import pyarrow.parquet as pq

    meta = verificar(pasta, TIPO, NOMES)
    p = pq.ParquetFile(Path(pasta) / "distancias.parquet")
    if not p.schema_arrow.equals(SCHEMA) or p.metadata.num_rows != meta["dados"].get(
        "total"
    ):
        raise ValueError("Esquema ou contagem de distâncias divergente")
    anterior = 0
    for batch in p.iter_batches(batch_size=LOTE, use_threads=False):
        for r in batch.to_pylist():
            v = r["dist_divisa_m_epsg5880"]
            if r["linha"] <= anterior or v is None or not np.isfinite(v) or v < 0:
                raise ValueError("Linha ou distância inválida")
            anterior = r["linha"]
    return meta
