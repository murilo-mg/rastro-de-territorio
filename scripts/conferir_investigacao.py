"""Oráculo independente para o recorte histórico do Dia 8, sem rede."""

import csv
import json
from collections import Counter
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from statistics import median

from rastro.geo.conferencia import conferir_conteudo

AVISOS = {date.fromisoformat(d) for d in ("2026-07-10", "2026-07-22", "2026-08-12")}
JANELAS = (14, 28, 42)
RAIOS = (250, 500, 1000, 2000, 3000)


def conferir(site):
    meta, mapa = conferir_conteudo(site)
    dias = {}
    estados = Counter()
    ate = Counter()
    pares = Counter()
    for p in mapa["periodos"]:
        d = p["diagnostico"]
        if p["sintetico"] or d is None or d["distancias"] is None:
            raise ValueError("A evidência histórica exige diagnósticos e distâncias completos")
        with (site / "resultados" / p["execucao_sha256"] / "por_dia.csv").open(
            encoding="utf-8", newline=""
        ) as arquivo:
            for linha in csv.DictReader(arquivo):
                dia = date.fromisoformat(linha["dia_utc"])
                if dia in dias:
                    raise ValueError("Data duplicada")
                dias[dia] = int(linha["deteccoes"])
        estados.update(d["comparacao"])
        ate.update({r: d["distancias"]["ate_m"][str(r)] for r in RAIOS})
        pares.update({(a, b): n for a, b, n in d["pares_divergentes"]})
    candidatos = []
    avaliados = 0
    for dia, n in sorted(dias.items()):
        classificacoes = []
        for janela in JANELAS:
            anteriores = [dia - timedelta(days=i) for i in range(1, janela + 1)]
            if dia in AVISOS or any(a not in dias or a in AVISOS for a in anteriores):
                classificacoes.append(None)
                continue
            valores = [Fraction(dias[a]) for a in anteriores]
            centro = median(valores)
            mad = median(abs(v - centro) for v in valores)
            # Frações exatas, sem tolerância numérica perto do limiar.
            classificacoes.append(None if not mad else Fraction(6745, 10000) * (n-centro) / mad > Fraction(7,2))
        if None not in classificacoes:
            avaliados += 1
        if True in classificacoes:
            candidatos.append({"data": dia.isoformat(), "n": n, "picos": classificacoes})
    semanas = []
    for dia in sorted(dias):
        if dia.weekday() != 0:
            continue
        intervalo = [dia + timedelta(days=i) for i in range(7)]
        if all(d in dias for d in intervalo):
            semanas.append({"inicio": dia.isoformat(), "fim": intervalo[-1].isoformat(),
                            "n": sum(dias[d] for d in intervalo),
                            "avisos": len(AVISOS.intersection(intervalo))})
    categorias = Counter(
        "incompletos" if None in d["picos"] else "emTodas" if all(d["picos"]) else "variaveis"
        for d in candidatos
    )
    return {
        "catalogo_sha256": meta["catalogo_sha256"],
        "mapa_manifesto_sha256": meta["sha256"],
        "dias": len(dias),
        "avaliadosEmTodas": avaliados,
        "candidatos": candidatos,
        "semanas": semanas,
        "categorias": dict(sorted(categorias.items())),
        "espacial": {
            "comparacao": dict(estados),
            "distancias": [{"raio": r, "ate": ate[r], "acima": estados["divergencia"]-ate[r]} for r in RAIOS],
            "pares": [{"a": a, "b": b, "n": n} for (a,b), n in sorted(pares.items(),key=lambda item:(-item[1],item[0]))],
        },
    }


if __name__ == "__main__":
    print(json.dumps(conferir(Path(__file__).resolve().parents[1] / "site"), indent=2, sort_keys=True))
