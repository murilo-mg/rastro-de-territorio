"""Experimento com amostras de reflectância de superfície na mesma grade.

Não lê imagens nem interpreta diferenças espectrais como classes de queima.
"""

from dataclasses import dataclass
from datetime import date
from math import isfinite
from statistics import median

# Produtos e pares aceitos. O chamador deve entregar reflectâncias já calibradas.
BANDAS = {
    "S2_L2A": ("B8A", "B12", 20),
    "L8_C2_L2": ("SR_B5", "SR_B7", 30),
    "L9_C2_L2": ("SR_B5", "SR_B7", 30),
}


@dataclass(frozen=True)
class Cena:
    identificador: str
    produto: str
    data: date
    epsg: int
    x0: float
    y0: float
    largura: int
    altura: int
    resolucao_m: int
    nir: str
    swir: str

    def __post_init__(self):
        if (
            not isinstance(self.identificador, str)
            or not self.identificador.strip()
            or type(self.data) is not date
            or type(self.epsg) is not int
            or not (32601 <= self.epsg <= 32660 or 32701 <= self.epsg <= 32760)
            or any(
                type(v) not in (int, float) or not isfinite(v)
                for v in (self.x0, self.y0)
            )
            or any(type(v) is not int or v < 1 for v in (self.largura, self.altura))
            or BANDAS.get(self.produto) != (self.nir, self.swir, self.resolucao_m)
        ):
            raise ValueError("Metadados, bandas ou grade UTM inválidos")

    @property
    def grade(self):
        return (
            self.epsg,
            self.x0,
            self.y0,
            self.largura,
            self.altura,
            self.resolucao_m,
        )


@dataclass(frozen=True)
class Amostra:
    nir: float | None
    swir: float | None
    qualidade: int  # SCL ou QA_PIXEL
    saturacao: int | None = None  # QA_RADSAT obrigatório para Landsat


def nbr(produto, pixel):
    """Máscara conservadora sobre reflectância física, nunca DN bruto."""
    if produto not in BANDAS:
        raise ValueError("Produto óptico desconhecido")
    qa = pixel.qualidade
    if type(qa) is not int or not 0 <= qa <= 65535:
        return None
    if produto == "S2_L2A":
        if qa not in (4, 5) or pixel.saturacao is not None:
            return None
    else:
        # QA_PIXEL exige clear, sem fill/dilatação/cirrus/nuvem/sombra/neve/água.
        # Exclui também confiança média/alta e valores reservados de confiança.
        if (qa & 0xFF) != 64 or (qa & 0xAA00):
            return None
        if type(pixel.saturacao) is not int or pixel.saturacao != 0:
            return None
    a, b = pixel.nir, pixel.swir
    if any(type(x) not in (int, float) or not 0 <= x <= 1 for x in (a, b)):
        return None
    if a + b == 0:
        return None
    return (a - b) / (a + b)


def comparar(antes, depois, pixels_antes, pixels_depois):
    """Grades norte-acima, sem rotação, em ordem de linha, até 65.536 pares."""
    if antes.identificador == depois.identificador or antes.data >= depois.data:
        raise ValueError("As cenas devem ser distintas e cronológicas")
    if antes.produto != depois.produto or antes.grade != depois.grade:
        raise ValueError("É necessário usar o mesmo produto e a mesma grade")
    n = antes.largura * antes.altura
    if n > 65536 or len(pixels_antes) != n or len(pixels_depois) != n:
        raise ValueError("Quantidade de pixels incompatível com o recorte experimental")
    valores = []
    for a, b in zip(pixels_antes, pixels_depois, strict=True):
        x, y = nbr(antes.produto, a), nbr(depois.produto, b)
        valores.append(None if x is None or y is None else x - y)
    validos = [v for v in valores if v is not None]
    return {
        "antes": antes.identificador,
        "depois": depois.identificador,
        "pares": n,
        "pares_validos": len(validos),
        "fracao_valida": len(validos) / n,
        "dnbr": valores,
        "mediana_dnbr": median(validos) if validos else None,
    }
