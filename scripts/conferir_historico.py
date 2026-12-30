"""Conferência offline da extensão, com contagens e limites reproduzíveis."""

import argparse
import json
from pathlib import Path

from rastro.geo.conferencia import conferir_conteudo
from rastro.historico import verificar, ficha


def conferir(portal):
    conferir_conteudo(portal)
    dados = verificar(portal)
    inpe = dados["inpe"]
    mapa = dados["mapbiomas"]
    meses = [r for v in inpe.values() for r in v if r is not None]
    fontes = json.loads((portal / "historico/fontes.json").read_bytes())
    arquivos = [p for p in portal.rglob("*") if p.is_file()]
    historico = list((portal / "historico").iterdir())
    return {
        "municipios_referencia": len(dados["codigos"]),
        "municipios_com_deteccoes": sum(
            any(r[i] > 0 for r in meses) for i in range(1, 63)
        ),
        "municipios_com_area_queimada": sum(
            any(r["anual"][i] > 0 for r in mapa.values()) for i in range(1, 63)
        ),
        "inpe": {
            "anos": list(inpe),
            "meses_validos": len(meses),
            "deteccoes": sum(r[0] for r in meses),
            "sem_codigo": sum(r[-1] for r in meses),
            "totais_anuais": {
                ano: sum(r[0] for r in rows if r is not None)
                for ano, rows in inpe.items()
            },
            "lacunas": [
                f"{ano}-{i + 1:02}"
                for ano, rows in inpe.items()
                for i, r in enumerate(rows)
                if r is None
            ],
        },
        "mapbiomas": {
            "anos": list(mapa),
            "meses_validos": sum(len(v["mensal"]) for v in mapa.values()),
            "totais_anuais_centihectares": {
                ano: v["anual"][0] for ano, v in mapa.items()
            },
            "max_desvio_municipios_centihectares": max(
                abs(r[0] - sum(r[1:]))
                for v in mapa.values()
                for r in [v["anual"], *v["mensal"]]
            ),
            "max_desvio_anual_mensal_centihectares": max(
                abs(v["anual"][i] - sum(r[i] for r in v["mensal"]))
                for v in mapa.values()
                for i in range(63)
            ),
        },
        "arquivos_origem": len(fontes["arquivos"]),
        "bytes_origem": sum(v["bytes"] for v in fontes["arquivos"].values()),
        "arquivos_site": len(arquivos),
        "bytes_site": sum(p.stat().st_size for p in arquivos),
        "maior_arquivo_site": max(p.stat().st_size for p in arquivos),
        "bytes_historico": sum(p.stat().st_size for p in historico),
        "html_historico": ficha((portal / "historico/index.html").read_bytes()),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--portal", type=Path, default=Path("site"))
    print(
        json.dumps(
            conferir(p.parse_args().portal),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
