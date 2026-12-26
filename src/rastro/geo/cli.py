"""Comandos geo carregados apenas quando solicitados."""

import argparse
import json
from pathlib import Path

from ..leitor import PERFIS
from ..recorte import Recorte


def main(argv):
    parser = argparse.ArgumentParser(prog="rastro geo")
    sub = parser.add_subparsers(dest="comando", required=True)
    m = sub.add_parser(
        "preparar", help="Validar e preservar ZIPs oficiais IBGE AM 2025"
    )
    m.add_argument("--municipios", type=Path, required=True)
    m.add_argument("--uf", type=Path, required=True)
    m.add_argument("--saida", type=Path, required=True)
    d = sub.add_parser(
        "diagnosticar",
        help="Criar diagnóstico espacial independente do resultado histórico",
    )
    d.add_argument("--snapshot", type=Path, required=True)
    d.add_argument("--malha", type=Path, required=True)
    d.add_argument("--mes", type=Recorte, required=True)
    d.add_argument("--perfil", choices=PERFIS, default="mensal")
    d.add_argument(
        "--crs-origem",
        choices=["EPSG:4326", "EPSG:4674"],
        required=True,
        help="Hipótese/declarado pelo operador; não autenticado",
    )
    d.add_argument("--saida", type=Path, required=True)
    b = sub.add_parser(
        "distancias", help="Distância aproximada à divisa (não muda diagnóstico)"
    )
    b.add_argument("--malha", type=Path, required=True)
    b.add_argument("--diagnostico", type=Path, required=True)
    b.add_argument("--saida", type=Path, required=True)
    v = sub.add_parser("verificar", help="Conferir integridade interna do artefato geo")
    v.add_argument("tipo", choices=["malha", "diagnostico", "distancias", "mapa"])
    v.add_argument("pasta", type=Path)
    q = sub.add_parser(
        "consultar", help="Agregar diagnóstico local usando DuckDB sem extensão remota"
    )
    q.add_argument("pasta", type=Path)
    q.add_argument(
        "--por", choices=["comparacao", "topologia", "h3_r6"], default="comparacao"
    )
    pub = sub.add_parser(
        "publicar-mapa", help="Gerar portal novo com mapa e diagnóstico espacial"
    )
    pub.add_argument("--portal", type=Path, required=True)
    pub.add_argument("--malha", type=Path, required=True)
    pub.add_argument("--diagnostico", type=Path, action="append", default=[])
    pub.add_argument("--distancias", type=Path, action="append", default=[])
    pub.add_argument("--saida", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.comando == "preparar":
            from .malha import preparar_malha

            resultado = preparar_malha(args.municipios, args.uf, args.saida)
        elif args.comando == "diagnosticar":
            from .diagnostico import diagnosticar

            resultado = diagnosticar(
                args.snapshot,
                args.malha,
                args.saida,
                recorte=args.mes,
                perfil=args.perfil,
                crs_origem=args.crs_origem,
            )
        elif args.comando == "distancias":
            from .distancias import calcular

            resultado = calcular(args.malha, args.diagnostico, args.saida)
        elif args.comando == "verificar":
            if args.tipo == "malha":
                from .malha import verificar_malha

                resultado = verificar_malha(args.pasta)
            elif args.tipo == "diagnostico":
                from .diagnostico import verificar_diagnostico

                resultado = verificar_diagnostico(args.pasta)
            elif args.tipo == "mapa":
                from .publicacao import verificar_mapa

                resultado = verificar_mapa(args.pasta)
            else:
                from .distancias import verificar_distancias

                resultado = verificar_distancias(args.pasta)
        elif args.comando == "publicar-mapa":
            from .publicacao import publicar_mapa

            resultado = publicar_mapa(
                args.portal,
                args.malha,
                args.saida,
                diagnosticos=args.diagnostico,
                distancias=args.distancias,
            )
        else:
            from .consultas import consultar

            resultado = consultar(args.pasta, args.por)
    except ImportError:
        parser.exit(2, 'Instale a camada geo: python -m pip install ".[geo]"\n')
    except Exception as erro:
        # Erros de GDAL, GEOS, Arrow, DuckDB e de I/O não publicam resultados parciais.
        parser.exit(2, f"Não foi possível concluir o comando geo: {erro}\n")
    print(json.dumps(resultado, ensure_ascii=False, sort_keys=True, indent=2))
