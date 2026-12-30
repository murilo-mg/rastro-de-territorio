"""Recorte controlado de Sentinel-2 C1 L2A, tile 20MMS, sem reprojeção."""

from datetime import datetime
from hashlib import file_digest
from pathlib import Path

from .optica import Amostra, Cena, comparar, nbr

GRADE = (20, 0, 399960, 0, -20, 9200020)
LADO = 256
BANDAS = {"nir08": "B8A.tif", "swir22": "B12.tif", "scl": "SCL.tif"}


def calibrar(dn):
    # Earth Search sentinel-2-c1-l2a, sem harmonização. DN 0 é nodata.
    if type(dn) is not int or not 1000 <= dn <= 11000:
        return None
    return (dn - 1000) / 10000


def conferir(arquivo, ficha):
    if arquivo.stat().st_size != ficha["bytes"]:
        raise ValueError(f"Tamanho divergente em {arquivo.name}")
    with arquivo.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != ficha["sha256"]:
            raise ValueError(f"SHA-256 divergente em {arquivo.name}")


def validar_grade(src, tipo):
    if (
        src.crs is None
        or src.crs.to_epsg() != 32720
        or src.transform[:6] != GRADE
        or src.shape != (5490, 5490)
        or src.dtypes != (tipo,)
        or src.nodata != 0
    ):
        raise ValueError("Grade ou banda incompatível com o recorte 20MMS")


def ler(pasta, item, janelas):
    import rasterio
    from rasterio.windows import Window

    for x, y in janelas:
        if any(type(k) is not int or not 0 <= k <= 5490 - LADO for k in (x, y)):
            raise ValueError("Janela fora da cena")
    dados = {par: {} for par in janelas}
    for chave, nome in BANDAS.items():
        arquivo = Path(pasta) / item["id"] / nome
        conferir(arquivo, item["arquivos"][chave])
        with rasterio.open(arquivo, driver="GTiff") as src:
            validar_grade(src, "uint8" if chave == "scl" else "uint16")
            for x, y in janelas:
                dados[x, y][chave] = (
                    src.read(1, window=Window(x, y, LADO, LADO)).ravel().tolist()
                )
    data = datetime.fromisoformat(item["datetime"]).date()
    for (x, y), b in dados.items():
        cena = Cena(
            item["id"],
            "S2_L2A",
            data,
            32720,
            GRADE[2] + 20 * x,
            GRADE[5] - 20 * y,
            LADO,
            LADO,
            20,
            "B8A",
            "B12",
        )
        yield (
            cena,
            [
                Amostra(calibrar(a), calibrar(s), q)
                for a, s, q in zip(b["nir08"], b["swir22"], b["scl"], strict=True)
            ],
        )


def analisar(pasta, itens, janelas):
    a, b = itens
    for (ca, pa), (cb, pb) in zip(
        ler(pasta, a, janelas), ler(pasta, b, janelas), strict=True
    ):
        r = comparar(ca, cb, pa, pb)
        matrizes = {
            "antes": [nbr(ca.produto, p) for p in pa],
            "depois": [nbr(cb.produto, p) for p in pb],
            "dnbr": r.pop("dnbr"),
        }
        r.update(epsg=ca.epsg, x0=ca.x0, y0=ca.y0, lado=LADO, resolucao_m=20)
        yield r, matrizes
