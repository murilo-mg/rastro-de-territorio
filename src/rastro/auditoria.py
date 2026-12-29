"""Revisão offline do site cartográfico e cópia verificável para recuperação."""

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

from .geo.conferencia import conferir_conteudo
from .portal import LIMITE_PORTAL, LIMITE_MESES
from .recorte import Recorte
from .resultado import _ler_regular


def _inventario(raiz, destino=None):
    arquivos = {}
    total = 0
    for item in sorted(raiz.rglob("*")):
        relativo = item.relative_to(raiz)
        if item.is_symlink():
            raise ValueError("Link na publicação")
        if item.is_dir():
            continue
        bruto = _ler_regular(item, min(25 * 1024**2, LIMITE_PORTAL - total))
        total += len(bruto)
        arquivos[str(relativo)] = hashlib.sha256(bruto).hexdigest()
        if destino is not None:
            alvo = destino / relativo
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with alvo.open("xb") as saida:
                saida.write(bruto)
    return arquivos


def _pendencias(meses, agora):
    ultimo = (
        agora.astimezone(timezone.utc).date().replace(day=1) - timedelta(days=1)
    ).isoformat()[:7]
    if meses[-1] > ultimo:
        raise ValueError("O catálogo contém mês ainda aberto ou futuro")
    atual = meses[0]
    ausentes = []
    for _ in range(LIMITE_MESES):
        if atual > ultimo:
            break
        if atual not in meses:
            ausentes.append(atual)
        atual = Recorte(atual).fim.date().isoformat()[:7]
    if atual <= ultimo:
        raise ValueError("Horizonte acima de 120 meses. Revise a retenção da série.")
    return ultimo, ausentes


def auditar(site, *, copiar_para=None, agora=None):
    site = Path(site)
    meta, mapa = conferir_conteudo(site)
    periodos = mapa["periodos"]
    meses = [p["mes"] for p in periodos]
    if any(p["sintetico"] for p in periodos):
        raise ValueError("Publicação com dados sintéticos")
    limite, faltam = _pendencias(meses, agora or datetime.now(timezone.utc))
    inventario = _inventario(site)
    if copiar_para is not None:
        destino = Path(copiar_para)
        if (
            destino.is_symlink()
            or destino.exists()
            or destino.resolve().is_relative_to(site.resolve())
        ):
            raise ValueError("Escolha um destino novo fora do site")
        destino.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir=destino.parent, prefix=".rastro-copia-"
        ) as tmp:
            copia = Path(tmp) / "site"
            copia.mkdir()
            if (
                _inventario(site, copia) != inventario
                or _inventario(copia) != inventario
            ):
                raise ValueError("A cópia não corresponde ao inventário")
            if conferir_conteudo(copia)[0] != meta:
                raise ValueError("Manifesto da cópia divergente")
            if destino.is_symlink() or destino.exists():
                raise ValueError("Destino já existe")
            os.rename(copia, destino)
    return {
        "escopo": "arquivos públicos, sem reprocessamento da geometria ou da fonte",
        "catalogo_sha256": meta["catalogo_sha256"],
        "mapa_manifesto_sha256": meta["sha256"],
        "inventario_sha256": hashlib.sha256(
            json.dumps(inventario, sort_keys=True).encode()
        ).hexdigest(),
        "arquivos": len(inventario),
        "deteccoes": sum(p["total"] for p in periodos),
        "meses": len(meses),
        "ultimo_publicado": meses[-1],
        "ultimo_encerrado_utc": limite,
        "meses_pendentes": faltam,
        "sem_diagnostico": [p["mes"] for p in periodos if p["diagnostico"] is None],
        "copia_verificada": copiar_para is not None,
    }


def main(argv):
    parser = argparse.ArgumentParser(prog="rastro auditar", description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument(
        "--copiar-para", type=Path, help="Diretório novo para backup ou restauração"
    )
    args = parser.parse_args(argv)
    try:
        dados = auditar(args.site, copiar_para=args.copiar_para)
    except (OSError, ValueError, KeyError, AttributeError, TypeError, IndexError) as e:
        parser.exit(2, f"Falha na conferência da publicação: {e}\n")
    print(json.dumps(dados, ensure_ascii=False, indent=2))
    if dados["meses_pendentes"] or dados["sem_diagnostico"]:
        parser.exit(1)
