"""Atualização incremental, limitada e reproduzível do catálogo mensal."""

import shutil
import tempfile
from pathlib import Path

from .coleta import coletar_mes, ler_aquisicao, url_mensal
from .execucao import executar_snapshot
from .exportacao import exportar_resultado
from .portal import LIMITE_MESES, gerar_portal
from .recorte import Recorte
from .resultado import verificar_resultado


def meses_entre(inicio, fim):
    """Lista inclusivamente os meses no intervalo, com teto operacional."""
    a = Recorte(inicio).inicio.year * 12 + Recorte(inicio).inicio.month
    b = Recorte(fim).inicio.year * 12 + Recorte(fim).inicio.month
    quantidade = b - a + 1
    if quantidade < 1:
        raise ValueError("O mês final precisa ser igual ou posterior ao inicial")
    if quantidade > LIMITE_MESES:
        raise ValueError(f"Intervalo limitado a {LIMITE_MESES} meses")
    saida = []
    for indice in range(a - 1, b):
        ano, mes = divmod(indice, 12)
        valor = f"{ano:04d}-{mes + 1:02d}"
        # Valida antecipadamente calendário e encerramento do mês.
        url_mensal(valor)
        saida.append(valor)
    return saida


def atualizar_periodos(inicio, fim, *, resultados, coletas, saida):
    """Busca só meses ausentes, verifica cada resultado e gera nova publicação.

    `resultados` pode apontar para resultados locais ou para as pastas de
    resultados já publicadas em `site/resultados`. A pasta de saída deve ser
    nova; nenhum conteúdo existente é substituído.
    """
    meses_pedidos = meses_entre(inicio, fim)
    raiz_resultados, raiz_coletas = Path(resultados), Path(coletas)
    if raiz_coletas.is_symlink():
        raise ValueError("A pasta de coletas não pode ser um link simbólico")
    existentes, por_mes = [], {}
    for pasta in sorted(raiz_resultados.iterdir()):
        if not pasta.is_dir() or pasta.is_symlink():
            continue
        r = verificar_resultado(pasta).execucao
        mes = r.manifesto["recorte"]["inicio_inclusive"][:7]
        if mes in por_mes:
            raise ValueError(f"Há duas revisões de {mes} em {raiz_resultados}; escolha uma")
        por_mes[mes] = (pasta, r.snapshot_sha256)
        existentes.append((pasta, r.execucao_sha256))

    raiz_coletas.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rastro-atualizacao-") as temporario:
        raiz_trabalho = Path(temporario) / "resultados"
        raiz_trabalho.mkdir()
        caminhos = []
        for pasta, nome in existentes:
            destino = raiz_trabalho / nome
            shutil.copytree(pasta, destino)
            caminhos.append(destino)
        aquisicoes = []
        for mes in meses_pedidos:
            if mes in por_mes:
                continue
            registros = sorted(raiz_coletas.glob(f"{mes}-*/aquisicao.json"))
            if len(registros) > 1:
                raise ValueError(f"Há mais de uma aquisição para {mes}; escolha qual revisão processar")
            if registros:
                meta = ler_aquisicao(registros[0])
                snapshot = registros[0].parent / "snapshots" / meta["sha256"]
                if not snapshot.is_dir() or snapshot.is_symlink():
                    raise ValueError(f"Snapshot da aquisição de {mes} não encontrado")
            else:
                snapshot = coletar_mes(mes, raiz_coletas)
                registros = [snapshot.parent.parent / "aquisicao.json"]
                meta = ler_aquisicao(registros[0])
            if meta["mes"] != mes or snapshot.name != meta["sha256"]:
                raise ValueError(f"Aquisição não corresponde ao snapshot de {mes}")
            execucao = executar_snapshot(snapshot, perfil="mensal", recorte=Recorte(mes))
            caminho, _ = exportar_resultado(execucao, raiz_trabalho)
            por_mes[mes] = (caminho, execucao.snapshot_sha256)
            caminhos.append(caminho)
            aquisicoes.append(registros[0])

        for mes, (pasta, snapshot_sha256) in por_mes.items():
            registro = raiz_coletas / f"{mes}-{snapshot_sha256}" / "aquisicao.json"
            if registro.is_file() and not registro.is_symlink() and registro not in aquisicoes:
                aquisicoes.append(registro)
        if not caminhos:
            raise ValueError("Nenhum resultado disponível para gerar a publicação")
        return gerar_portal(caminhos, saida, aquisicoes=aquisicoes)
