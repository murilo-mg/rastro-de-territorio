"""Recorte mensal explícito; mantém Amazonas e o satélite de referência."""

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cached_property


@dataclass(frozen=True)
class Recorte:
    mes: str = "2025-08"

    def __post_init__(self):
        if type(self.mes) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", self.mes):
            raise ValueError("Mês inválido: use AAAA-MM")
        try:
            inicio = datetime.fromisoformat(self.mes + "-01")
            if not 2003 <= inicio.year <= 9998:
                raise ValueError()
        except ValueError as erro:
            raise ValueError("Mês inválido: use AAAA-MM, entre 2003 e 9998") from erro

    @cached_property
    def inicio(self):
        return datetime.fromisoformat(self.mes + "-01").replace(tzinfo=timezone.utc)

    @cached_property
    def fim(self):
        d = self.inicio
        return d.replace(year=d.year + 1, month=1) if d.month == 12 else d.replace(month=d.month + 1)

    @property
    def descricao(self):
        return {"estado_id": 13, "satelite": "AQUA_M-T",
                "inicio_inclusive": self.inicio.isoformat(), "fim_exclusive": self.fim.isoformat(),
                "fuso_agregacao": "UTC"}

    @classmethod
    def do_manifesto(cls, valor):
        if type(valor) is not dict or type(valor.get("inicio_inclusive")) is not str:
            raise ValueError("Recorte inválido")
        recorte = cls(valor["inicio_inclusive"][:7])
        if valor != recorte.descricao or type(valor.get("estado_id")) is not int:
            raise ValueError("Recorte mensal não suportado")
        return recorte
