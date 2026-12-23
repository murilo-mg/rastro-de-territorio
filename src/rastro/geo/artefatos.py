"""Identidade, publicação local atômica e contrato GeoParquet."""

import hashlib
import json
import os
import shutil
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from pyproj import CRS

LIMITE_ARQUIVO = 512 * 1024**2
LIMITE_MANIFESTO = 128 * 1024
MANIFESTO = "manifesto.json"


def canonico(obj):
    return json.dumps(
        obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def identidade(obj):
    return hashlib.sha256(canonico(obj)).hexdigest()


def arquivo_info(caminho, destino=None):
    """Hash do fluxo efetivamente copiado; recusa links, especiais e alterações."""
    caminho = Path(caminho)
    digest = hashlib.sha256()
    with os.fdopen(
        os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as f:
        antes = os.fstat(f.fileno())
        if not stat.S_ISREG(antes.st_mode) or not 0 < antes.st_size <= LIMITE_ARQUIVO:
            raise ValueError(f"Arquivo geo inválido: {caminho.name}")
        n = 0
        while bloco := f.read(1024 * 1024):
            n += len(bloco)
            if n > LIMITE_ARQUIVO:
                raise ValueError("Limite de arquivo geo excedido")
            digest.update(bloco)
            if destino is not None:
                destino.write(bloco)
        depois = os.fstat(f.fileno())
        assinatura = lambda m: (
            m.st_dev,
            m.st_ino,
            m.st_size,
            m.st_mtime_ns,
            m.st_ctime_ns,
        )
        if assinatura(antes) != assinatura(depois) or n != antes.st_size:
            raise ValueError("Arquivo geo mudou durante a leitura")
    if assinatura(antes) != assinatura(caminho.stat(follow_symlinks=False)):
        raise ValueError("Arquivo geo substituído durante a leitura")
    return {"sha256": digest.hexdigest(), "bytes": n}


@contextmanager
def publicar(saida):
    """Diretório novo, temporário irmão; nunca substituir um resultado existente."""
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    if saida.exists() or saida.is_symlink():
        raise ValueError("A saída geo deve ser um diretório novo")
    # Trava entre publicadores cooperativos deste caminho.
    trava = saida.parent / f".{saida.name}.geo.lock"
    fd = os.open(trava, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    tmp = None
    try:
        tmp = Path(tempfile.mkdtemp(prefix=".geo-", dir=saida.parent))
        yield tmp
        if saida.exists() or saida.is_symlink():
            raise ValueError("A saída geo apareceu durante a execução")
        for arq in tmp.iterdir():
            if arq.is_file():
                with arq.open("rb") as f:
                    os.fsync(f.fileno())
        tmp.rename(saida)
        tmp = None
    finally:
        if tmp is not None:
            shutil.rmtree(tmp)
        trava.unlink()


def finalizar(pasta, tipo, dados, nomes):
    corpo = {
        "versao": 1,
        "tipo": tipo,
        "dados": dados,
        "arquivos": {nome: arquivo_info(pasta / nome) for nome in sorted(nomes)},
    }
    meta = {**corpo, "sha256": identidade(corpo)}
    bruto = canonico(meta) + b"\n"
    if len(bruto) > LIMITE_MANIFESTO:
        raise ValueError("Manifesto geo excede o limite")
    (pasta / MANIFESTO).write_bytes(bruto)
    return meta


def verificar(pasta, tipo, nomes):
    pasta = Path(pasta)
    if pasta.is_symlink() or not pasta.is_dir():
        raise ValueError("Diretório geo inválido")
    if {p.name for p in pasta.iterdir()} != set(nomes) | {MANIFESTO}:
        raise ValueError("Conteúdo do diretório geo divergente")
    with os.fdopen(
        os.open(pasta / MANIFESTO, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("Manifesto geo não regular")
        bruto = f.read(LIMITE_MANIFESTO + 1)
    if len(bruto) > LIMITE_MANIFESTO:
        raise ValueError("Manifesto geo excede o limite")
    meta = json.loads(bruto)
    if not isinstance(meta, dict) or set(meta) != {
        "versao",
        "tipo",
        "dados",
        "arquivos",
        "sha256",
    }:
        raise ValueError("Formato do manifesto geo inválido")
    corpo = {k: v for k, v in meta.items() if k != "sha256"}
    if (
        type(meta["versao"]) is not int
        or meta["versao"] != 1
        or meta["tipo"] != tipo
        or identidade(corpo) != meta["sha256"]
        or not isinstance(meta["arquivos"], dict)
        or set(meta["arquivos"]) != set(nomes)
        or not isinstance(meta["dados"], dict)
    ):
        raise ValueError("Identidade geo divergente")
    for nome in nomes:
        if arquivo_info(pasta / nome) != meta["arquivos"][nome]:
            raise ValueError(f"Integridade geo inválida: {nome}")
    return meta


def esquema_geo(campos, epsg, tipos):
    geo = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "geometry_types": tipos,
                "crs": CRS.from_epsg(epsg).to_json_dict(),
            }
        },
    }
    return pa.schema(campos, metadata={b"geo": canonico(geo)})


def parquet_geo(caminho, epsg, tipos):
    arquivo = pq.ParquetFile(caminho)
    try:
        geo = json.loads((arquivo.schema_arrow.metadata or {})[b"geo"])
        col = geo["columns"]["geometry"]
        valido = (
            geo["version"] == "1.1.0"
            and geo["primary_column"] == "geometry"
            and col["encoding"] == "WKB"
            and col["crs"] is not None
            and CRS.from_json_dict(col["crs"]).to_epsg() == epsg
            and set(col["geometry_types"]) <= set(tipos)
            and bool(col["geometry_types"])
            and arquivo.schema_arrow.field("geometry").type == pa.binary()
        )
    except (KeyError, ValueError, TypeError, AttributeError) as erro:
        raise ValueError("Metadados GeoParquet inválidos") from erro
    if not valido:
        raise ValueError("CRS ou codificação GeoParquet incompatível")
    return arquivo


def escritor(caminho, esquema):
    return pq.ParquetWriter(caminho, esquema, compression="zstd", version="2.6")
