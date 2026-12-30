"""Reproduz a experiência do Dia 9 com os seis GeoTIFFs fixados."""

import argparse
import json
import subprocess
from pathlib import Path

from rastro.sentinel import BANDAS, analisar, conferir

JANELAS = [(4672, 1416), (3904, 1416), (3136, 1416)]
FICHAS = Path(__file__).resolve().parents[1] / "docs/evidencias/cenas_dia9.json"


def baixar(pasta, itens):
    for item in itens:
        destino = pasta / item["id"]
        destino.mkdir(parents=True, exist_ok=True)
        for chave, nome in BANDAS.items():
            arq = destino / nome
            ficha = item["arquivos"][chave]
            if not arq.exists():
                tmp = arq.with_suffix(".part")
                subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "-fsS",
                        "--retry",
                        "2",
                        "--max-time",
                        "240",
                        "--output",
                        str(tmp),
                        ficha["url"],
                    ],
                    check=True,
                )
                conferir(tmp, ficha)
                tmp.replace(arq)
            conferir(arq, ficha)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pasta", type=Path)
    p.add_argument(
        "--baixar", action="store_true", help="Baixar arquivos ausentes com curl"
    )
    p.add_argument(
        "--matrizes", type=Path, help="Diretório novo para os valores por pixel"
    )
    args = p.parse_args()
    itens = json.loads(FICHAS.read_text(encoding="utf-8"))
    if args.baixar:
        baixar(args.pasta, itens)
    if args.matrizes:
        args.matrizes.mkdir()
    resumo = []
    for i, (r, m) in enumerate(analisar(args.pasta, itens, JANELAS)):
        resumo.append(r)
        if args.matrizes:
            (args.matrizes / f"janela-{i + 1}.json").write_text(
                json.dumps(m, allow_nan=False), encoding="utf-8"
            )
    print(json.dumps(resumo, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
