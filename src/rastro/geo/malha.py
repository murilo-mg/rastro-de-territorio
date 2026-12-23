"""Malha oficial IBGE AM 2025, sem simplificação nem reparos silenciosos."""

import hashlib
import stat
import tempfile
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pyarrow as pa
import pyogrio
import pyproj
import shapely as s
from pyogrio.raw import read

from ..territorio import carregar_referencia
from .artefatos import (
    arquivo_info,
    escritor,
    esquema_geo,
    finalizar,
    parquet_geo,
    publicar,
    verificar,
)

BASE = "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/UFs/AM/"
FONTES = {
    "AM_Municipios_2025.zip": "6be84c61a9ad3c8510ea91b36a5da3b1860b580e5d3ddd29a6700c04a8e09b92",
    "AM_UF_2025.zip": "fe2ba73c325c8971332d7ac48e313b357dd279e8d4514281c7fcc49d7faaa3ed",
}
NOMES = (*FONTES, "municipios.parquet", "bordas.parquet")
LIMITE_DESCOMPACTADO = 128 * 1024**2
TIPOS = ["Polygon", "MultiPolygon"]
T_MALHA = "malha_ibge_am_2025"


def versoes():
    return {
        "shapely": s.__version__,
        "geos": s.geos_version_string,
        "pyproj": pyproj.__version__,
        "proj": pyproj.proj_version_str,
        "pyarrow": pa.__version__,
        "pyogrio": pyogrio.__version__,
        "gdal": pyogrio.__gdal_version_string__,
        "numpy": np.__version__,
    }


def _copiar_zip(origem, destino, nome):
    with destino.open("xb") as f:
        info = arquivo_info(origem, f)
    if info["sha256"] != FONTES[nome]:
        raise ValueError(f"SHA-256 oficial fixado não coincide: {nome}")
    return {**info, "url_referencia": BASE + nome}


def _extrair_zip(arquivo, pasta):
    prefixo = arquivo.stem
    obrigatorios = {prefixo + x for x in (".shp", ".shx", ".dbf", ".prj", ".cpg")}
    permitidos = obrigatorios | {prefixo + ".qmd", "LEIA-ME.txt"}
    membros = {}
    with ZipFile(arquivo) as z:
        infos = z.infolist()
        nomes = [i.filename for i in infos]
        if (
            len(set(nomes)) != len(nomes)
            or not obrigatorios <= set(nomes) <= permitidos
            or sum(i.file_size for i in infos) > LIMITE_DESCOMPACTADO
        ):
            raise ValueError("Estrutura ou tamanho ZIP fora do contrato")
        for i in infos:
            modo = i.external_attr >> 16
            if i.is_dir() or stat.S_ISLNK(modo) or i.flag_bits & 1:
                raise ValueError("Membro ZIP não permitido")
            digest = hashlib.sha256()
            n = 0
            with z.open(i) as origem, (pasta / i.filename).open("xb") as f:
                while bloco := origem.read(1024 * 1024):
                    n += len(bloco)
                    if n > i.file_size:
                        raise ValueError("Membro ZIP excedeu o tamanho declarado")
                    digest.update(bloco)
                    f.write(bloco)
            if n != i.file_size:
                raise ValueError("Tamanho de membro geográfico divergente")
            membros[i.filename] = {"sha256": digest.hexdigest(), "bytes": n}
    return pasta / (prefixo + ".shp"), membros


def _ler_shp(shp, colunas):
    meta, _, wkbs, campos = read(shp, columns=colunas)
    if pyproj.CRS.from_user_input(meta["crs"]).to_epsg() != 4674:
        raise ValueError("Malha deve declarar SIRGAS 2000 EPSG:4674")
    poligonos = s.from_wkb(wkbs)
    if (
        not len(poligonos)
        or any(s.is_missing(poligonos))
        or any(s.is_empty(poligonos))
        or not np.all(np.isin(s.get_type_id(poligonos), [3, 6]))
        or not np.isfinite(s.get_coordinates(poligonos)).all()
        or not np.all(s.is_valid(poligonos))
    ):
        raise ValueError("Geometria poligonal inválida; reparo automático recusado")
    return poligonos, dict(zip(meta["fields"], campos))


def _topologia(poligonos, uf):
    if len(uf) != 1 or not s.coverage_is_valid(poligonos):
        raise ValueError(
            "Cobertura municipal inválida (sobreposições ou arestas inconsistentes)"
        )
    uniao = s.coverage_union_all(poligonos)
    if not s.symmetric_difference(uniao, uf[0]).is_empty:
        raise ValueError("União dos municípios diverge da malha estadual oficial")
    return {
        "geometrias_validas": len(poligonos),
        "cobertura_valida": True,
        "diferenca_simetrica_uf_vazia": True,
        "vertices": int(sum(s.get_num_coordinates(poligonos))),
    }


def _gravar_bordas(pasta, poligonos):
    """Linhas completas em fragmentos, projeção auxiliar (não altera PIP)."""
    schema = esquema_geo([("geometry", pa.binary())], 5880, ["LineString"])
    transformar = pyproj.Transformer.from_crs(4674, 5880, always_xy=True).transform
    lote = []
    n = 0
    with escritor(pasta / "bordas.parquet", schema) as writer:
        for pol in poligonos:
            for linha in s.get_parts(s.boundary(pol)):
                xy = s.get_coordinates(linha)
                for i in range(0, len(xy) - 1, 256):
                    trecho = xy[i : i + 257]
                    x, y = transformar(trecho[:, 0], trecho[:, 1], errcheck=True)
                    geo = s.LineString(np.column_stack((x, y)))
                    lote.append({"geometry": s.to_wkb(geo, byte_order=1)})
                    n += 1
                    if len(lote) == 512:
                        writer.write_table(pa.Table.from_pylist(lote, schema=schema))
                        lote.clear()
        if lote:
            writer.write_table(pa.Table.from_pylist(lote, schema=schema))
    return n


def preparar_malha(municipios, uf, saida):
    with publicar(saida) as tmp:
        fontes = {}
        for origem, nome in zip((municipios, uf), FONTES):
            fontes[nome] = _copiar_zip(origem, tmp / nome, nome)
        with tempfile.TemporaryDirectory(prefix="rastro-shp-") as pasta:
            municipal, estadual_dir = (
                Path(pasta) / "municipal",
                Path(pasta) / "estadual",
            )
            municipal.mkdir()
            estadual_dir.mkdir()
            shp, membros = _extrair_zip(tmp / next(iter(FONTES)), municipal)
            fontes[next(iter(FONTES))]["membros"] = membros
            polys, campos = _ler_shp(shp, ["CD_MUN", "NM_MUN", "CD_UF"])
            shp_uf, membros = _extrair_zip(tmp / "AM_UF_2025.zip", estadual_dir)
            fontes["AM_UF_2025.zip"]["membros"] = membros
            estadual, atributos = _ler_shp(shp_uf, ["CD_UF"])
        ref = carregar_referencia()
        codigos = campos["CD_MUN"].tolist()
        if (
            len(codigos) != 62
            or set(codigos) != set(ref.municipios)
            or any(str(x) != "13" for x in campos["CD_UF"])
            or atributos["CD_UF"].tolist() != ["13"]
        ):
            raise ValueError(
                "Códigos da malha não correspondem aos 62 municípios DTB do AM"
            )
        topologia = _topologia(polys, estadual)
        ordem = np.argsort(codigos)
        schema = esquema_geo(
            [
                ("municipio_id", pa.string()),
                ("nome", pa.string()),
                ("geometry", pa.binary()),
            ],
            4674,
            TIPOS,
        )
        with escritor(tmp / "municipios.parquet", schema) as writer:
            for idx in ordem:
                codigo = codigos[idx]
                writer.write_table(
                    pa.Table.from_pylist(
                        [
                            {
                                "municipio_id": codigo,
                                "nome": ref.municipios[codigo],
                                "geometry": s.to_wkb(polys[idx], byte_order=1),
                            }
                        ],
                        schema=schema,
                    )
                )
        fragmentos = _gravar_bordas(tmp, polys)
        return finalizar(
            tmp,
            T_MALHA,
            {
                "edicao": 2025,
                "fontes": fontes,
                "referencia_dtb": ref.descricao["manifesto_sha256"],
                "crs": "EPSG:4674",
                "topologia": topologia,
                "bordas": {
                    "crs": "EPSG:5880",
                    "fragmentos": fragmentos,
                    "segmentos_maximos": 256,
                },
                "versoes": versoes(),
            },
            NOMES,
        )


def verificar_malha(pasta):
    meta = verificar(pasta, T_MALHA, NOMES)
    for nome, sha in FONTES.items():
        if meta["arquivos"][nome]["sha256"] != sha:
            raise ValueError(
                "Fonte municipal não corresponde aos bytes oficiais fixados"
            )
    p = Path(pasta)
    if parquet_geo(
        p / "municipios.parquet", 4674, TIPOS
    ).metadata.num_rows != 62 or parquet_geo(
        p / "bordas.parquet", 5880, ["LineString"]
    ).metadata.num_rows != meta["dados"].get("bordas", {}).get("fragmentos"):
        raise ValueError("Contagens da malha divergentes")
    return meta
