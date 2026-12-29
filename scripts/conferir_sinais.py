"""Oráculo independente para as séries estaduais e para a recorrência do atlas."""

import csv
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from rastro.geo.conferencia import conferir_conteudo

AVISOS = {date.fromisoformat(d) for d in ("2026-07-10", "2026-07-22", "2026-08-12")}


def conferir(site):
    meta, mapa = conferir_conteudo(site)
    por_dia = {}
    frequencias = Counter()
    for p in mapa["periodos"]:
        if p["sintetico"] or p["diagnostico"] is None:
            raise ValueError(
                "A conferência requer meses observacionais com diagnóstico"
            )
        caminho = site / "resultados" / p["execucao_sha256"] / "por_dia.csv"
        with caminho.open(encoding="utf-8", newline="") as arq:
            for linha in csv.DictReader(arq):
                por_dia[date.fromisoformat(linha["dia_utc"])] = int(linha["deteccoes"])
        frequencias.update({c for c, _ in p["diagnostico"]["h3"]})
    janelas = {}
    for k in (14, 28, 42):
        motivos = Counter()
        picos = []
        for dia, n in sorted(por_dia.items()):
            anteriores = [dia - timedelta(days=i) for i in range(1, k + 1)]
            if dia in AVISOS:
                motivos["aviso"] += 1
            elif not all(d in por_dia for d in anteriores):
                motivos["historico"] += 1
            elif AVISOS.intersection(anteriores):
                motivos["aviso"] += 1
            else:
                base = [por_dia[d] for d in anteriores]
                centro = median(base)
                mad = median(abs(v - centro) for v in base)
                if not mad:
                    motivos["constante"] += 1
                elif 6745 * (n - centro) > 35000 * mad:
                    picos.append(dia.isoformat())
        janelas[str(k)] = {
            "avaliados": len(por_dia) - motivos.total(),
            "exclusoes": dict(motivos),
            "picos": picos,
        }
    return {
        "catalogo_sha256": meta["catalogo_sha256"],
        "mapa_manifesto_sha256": meta["sha256"],
        "dias": len(por_dia),
        "deteccoes": sum(por_dia.values()),
        "janelas": janelas,
        "celulas_por_numero_de_meses": dict(
            sorted(Counter(frequencias.values()).items())
        ),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            conferir(Path(__file__).resolve().parents[1] / "site"),
            indent=2,
            sort_keys=True,
        )
    )
