"""python -m rastro: preserva, processa e exporta uma entrada local."""

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

from .execucao import executar_snapshot
from .exportacao import exportar_resultado
from .leitor import PERFIS
from .recorte import Recorte
from .snapshot import criar_snapshot
from .resultado import verificar_resultado
from .caderno import gerar_caderno


def _consultar(argv):
    comando = argv[0]
    parser = argparse.ArgumentParser(prog=f"python -m rastro {comando}", description=(
        "Confere a consistência interna de uma exportação local."
        if comando == "verificar" else "Gera um caderno HTML offline de uma exportação verificada."
    ))
    parser.add_argument("resultado", type=Path, help="Pasta completa de um resultado exportado")
    if comando == "verificar":
        parser.add_argument("--json", action="store_true", help="Resumo verificável por outro programa")
    else:
        parser.add_argument("--saida", type=Path, help="Arquivo .html fora da pasta do resultado")
    args = parser.parse_args(argv[1:])
    try:
        if comando == "caderno":
            caminho, reutilizado = gerar_caderno(args.resultado, args.saida)
            print("caderno:", "reutilizado" if reutilizado else "criado")
            print("arquivo:", caminho)
            print("Abra o arquivo .html no navegador; não é necessário servidor.")
            return
        r = verificar_resultado(args.resultado).execucao
    except (OSError, ValueError) as erro:
        parser.exit(2, f"Não foi possível concluir {comando}: {erro}\n")
    resumo = {
        "versao_verificacao": 1, "verificacao": "consistencia_interna",
        "execucao_sha256": r.execucao_sha256, "snapshot_sha256": r.snapshot_sha256,
        "selecionadas": r.resumo["selecionadas"], "dias_utc": len(r.agregacoes["por_dia_utc"]),
        "municipios_com_codigo": r.agregacoes["municipios_com_codigo"],
        "sem_municipio_id": r.agregacoes["sem_municipio_id"],
        "snapshot_reprocessado": False, "contexto_autenticado": False,
        "versao_manifesto": r.manifesto["versao_manifesto_execucao"],
        "matriz_municipal_disponivel": "por_municipio_dia_utc" in r.agregacoes,
    }
    if "conferencia_municipal" in r.manifesto["resultado"]:
        c = r.manifesto["resultado"]["conferencia_municipal"]
        resumo.update({k: c[k] for k in ("codigos_encontrados", "codigos_nao_encontrados",
                                         "grupos_com_nomes_divergentes")})
    if args.json:
        print(json.dumps(resumo, ensure_ascii=True, sort_keys=True))
    else:
        for campo, valor in resumo.items():
            print(f"{campo}: {valor}")
        print("Esquema, hash, somas e CSVs conferidos. A origem não foi autenticada.")


def _operar(argv):
    comando = argv[0]
    parser = argparse.ArgumentParser(prog=f"rastro {comando}")
    if comando == "atualizar":
        parser.add_argument("--inicio", required=True, help="Primeiro mês UTC, AAAA-MM")
        parser.add_argument("--fim", required=True, help="Último mês UTC, AAAA-MM")
        parser.add_argument("--resultados", type=Path, default=Path("site/resultados"),
                            help="Resultados verificados existentes (padrão: site/resultados)")
        parser.add_argument("--coletas", type=Path, default=Path("dados/coletas"))
        parser.add_argument("--saida", type=Path, required=True, help="Nova pasta do portal; não pode existir")
    elif comando == "coletar":
        parser.add_argument("--mes", required=True, help="Mês encerrado em UTC, AAAA-MM")
        parser.add_argument("--saida", type=Path, default=Path("dados/coletas"))
    else:
        parser.add_argument("resultados", nargs="+", type=Path, help="Uma exportação verificada por mês")
        if comando == "portal":
            parser.add_argument("--saida", type=Path, required=True, help="Nova pasta para publicação completa")
            parser.add_argument("--aquisicao", action="append", type=Path, default=[],
                                help="Registro aquisicao.json associado por mês e SHA-256; pode repetir")
        else:
            parser.add_argument("--porta", type=int, default=8000)
            parser.add_argument("--host-permitido", action="append", default=[])
    args = parser.parse_args(argv[1:])
    try:
        if comando == "atualizar":
            from .atualizacao import atualizar_periodos
            print("portal:", atualizar_periodos(args.inicio, args.fim, resultados=args.resultados,
                                                coletas=args.coletas, saida=args.saida))
        elif comando == "coletar":
            from .coleta import coletar_mes
            print("snapshot:", coletar_mes(args.mes, args.saida))
        elif comando == "portal":
            from .portal import gerar_portal
            print("portal:", gerar_portal(args.resultados, args.saida, aquisicoes=args.aquisicao))
        else:
            if not 1024 <= args.porta <= 65535:
                parser.error("--porta deve estar entre 1024 e 65535")
            try:
                import uvicorn
                from .api import criar_app
            except ImportError:
                parser.exit(2, 'Instale a API: python -m pip install ".[api]"\n')
            app = criar_app(args.resultados, hosts=["127.0.0.1", "localhost", *args.host_permitido])
            uvicorn.run(app, host="127.0.0.1", port=args.porta, proxy_headers=False,
                        server_header=False, limit_concurrency=32, timeout_keep_alive=5,
                        access_log=False)
    except (OSError, ValueError) as erro:
        parser.exit(2, f"Não foi possível concluir {comando}: {erro}\n")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "auditar":
        from .auditoria import main as auditar
        return auditar(argv[1:])
    if argv and argv[0] == "geo":
        from .geo.cli import main as geo_main
        return geo_main(argv[1:])
    if argv and argv[0] in ("portal", "coletar", "servir", "atualizar"):
        return _operar(argv)
    if argv and argv[0] in ("verificar", "caderno"):
        return _consultar(argv)
    parser = argparse.ArgumentParser(
        description="Detecções do INPE: Amazonas, mês configurável, AQUA_M-T.",
        epilog=("Outros comandos: verificar PASTA [--json]; "
                "caderno PASTA [--saida ARQUIVO.html]; "
                "portal, coletar, atualizar, servir, geo, auditar (use COMANDO --help)."),
    )
    entrada = parser.add_mutually_exclusive_group(required=True)
    entrada.add_argument("--csv", type=Path, help="CSV local a preservar em snapshot")
    entrada.add_argument("--snapshot", type=Path, help="Diretório de snapshot já existente")
    parser.add_argument("--mes", type=Recorte, default=Recorte(), metavar="AAAA-MM",
                        help="Mês em UTC (padrão: 2025-08)")
    parser.add_argument("--perfil", choices=PERFIS, default="fixture")
    parser.add_argument("--snapshots", type=Path, help="Raiz de snapshots para --csv")
    parser.add_argument("--saida", type=Path, default=Path("dados/resultados"))
    argumentos = parser.parse_args(argv)
    if argumentos.snapshot is not None and argumentos.snapshots is not None:
        parser.error("--snapshots só pode ser usado com --csv")
    try:
        diretorio = argumentos.snapshot
        if argumentos.csv is not None:
            diretorio = criar_snapshot(
                argumentos.csv,
                argumentos.snapshots or Path("dados/snapshots"),
                perfil=argumentos.perfil,
            ).diretorio
        resultado = executar_snapshot(diretorio, perfil=argumentos.perfil, recorte=argumentos.mes)
        saida, reutilizado = exportar_resultado(resultado, argumentos.saida)
    except (OSError, ValueError, UnicodeError, csv.Error, sqlite3.Error) as erro:
        parser.exit(2, f"Não foi possível concluir a execução: {erro}\n")
    print("snapshot_sha256:", resultado.snapshot_sha256)
    print("execucao_sha256:", resultado.execucao_sha256)
    print("ids_selecionados_unicos:", resultado.ids_selecionados_unicos)
    for campo, valor in resultado.resumo.items():
        print(f"{campo}: {valor}")
    print("dias_utc:", len(resultado.agregacoes["por_dia_utc"]))
    for campo in ("municipios_com_codigo", "sem_municipio_id", "municipios_com_nomes_divergentes"):
        print(f"{campo}: {resultado.agregacoes[campo]}")
    print("grupos_na_matriz_municipal:", len(resultado.agregacoes["por_municipio_dia_utc"]))
    print("referencia_municipal:", "IBGE DTB 2025; data-base 2025-12-31")
    conferencia = resultado.manifesto["resultado"]["conferencia_municipal"]
    for campo in ("codigos_encontrados", "codigos_nao_encontrados", "grupos_com_nomes_divergentes"):
        print(f"{campo}: {conferencia[campo]}")
    print("exportacao:", "reutilizada" if reutilizado else "criada")
    print("diretorio_resultado:", saida)


if __name__ == "__main__":
    main()
