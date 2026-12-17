"""Aquisição mensal do INPE: HTTPS fixo, sem URLs fornecidas pelo cliente."""

import csv
import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import ssl
import stat
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from .leitor import PERFIS, ler_csv
from .recorte import Recorte
from .snapshot import RESERVA_DISCO, criar_snapshot

BASE_INPE = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/mensal/Brasil/"
TIMEOUT = 30
PRAZO = 180
BLOCO = 64 * 1024
LIMITE_AQUISICAO = 4096


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Redirecionamento recusado; revise o endereço oficial no código")


def url_mensal(mes):
    recorte = Recorte(mes)
    if recorte.fim > datetime.now(timezone.utc):
        raise ValueError("A coleta aceita apenas meses encerrados em UTC")
    return BASE_INPE + f"focos_mensal_br_{mes.replace('-', '')}.csv"


def ler_aquisicao(caminho):
    """Lê um registro local limitado; associa bytes, sem autenticar o servidor."""
    caminho = Path(caminho)
    with os.fdopen(os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as arquivo:
        info = os.fstat(arquivo.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMITE_AQUISICAO:
            raise ValueError("Registro de aquisição não é arquivo regular ou excede o limite")
        bruto = arquivo.read(LIMITE_AQUISICAO + 1)
    if len(bruto) > LIMITE_AQUISICAO:
        raise ValueError("Registro de aquisição excede o limite")
    def sem_duplicatas(pares):
        dados = {}
        for chave, valor in pares:
            if chave in dados:
                raise ValueError("Chave duplicada no registro de aquisição")
            dados[chave] = valor
        return dados

    meta = json.loads(bruto.decode("utf-8"), object_pairs_hook=sem_duplicatas)
    campos = {"url", "bytes", "sha256", "acesso_em_utc", "etag", "last_modified",
              "mes", "linhas", "versao_coleta", "fonte", "licenca"}
    if type(meta) is not dict or set(meta) != campos:
        raise ValueError("Estrutura do registro de aquisição inválida")
    mes = meta["mes"]
    if type(mes) is not str or not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", mes):
        raise ValueError("Mês do registro de aquisição inválido")
    if (meta["url"] != BASE_INPE + f"focos_mensal_br_{mes.replace('-', '')}.csv"
            or type(meta["sha256"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", meta["sha256"]) is None
            or type(meta["bytes"]) is not int or not 0 < meta["bytes"] <= PERFIS["mensal"].bytes_arquivo
            or type(meta["linhas"]) is not int or not 0 < meta["linhas"] <= PERFIS["mensal"].linhas_dados
            or meta["versao_coleta"] != 1 or type(meta["versao_coleta"]) is not int
            or meta["fonte"] != "INPE / Programa Queimadas" or meta["licenca"] != "CC-BY-SA-4.0"):
        raise ValueError("Identidade do registro de aquisição inválida")
    try:
        acesso = datetime.fromisoformat(meta["acesso_em_utc"])
    except (TypeError, ValueError) as erro:
        raise ValueError("Data de acesso inválida") from erro
    if acesso.tzinfo is None or acesso.utcoffset().total_seconds() != 0:
        raise ValueError("Data de acesso precisa estar em UTC")
    for campo, limite in (("etag", 512), ("last_modified", 128)):
        valor = meta[campo]
        if type(valor) is not str or len(valor) > limite or any(ord(c) < 32 or ord(c) == 127 for c in valor):
            raise ValueError(f"Metadado de resposta inválido: {campo}")
    return meta


def _baixar(url, arquivo, abrir, limite, prazo):
    requisicao = Request(url, headers={"User-Agent": "RastroDeTerritorio/0.2 (+https://github.com/murilo-mg/rastro-de-territorio)",
                                      "Accept": "text/csv,application/octet-stream", "Accept-Encoding": "identity"})
    with abrir(requisicao, timeout=min(TIMEOUT, max(1, prazo - time.monotonic()))) as resposta:
        if resposta.status != 200 or resposta.geturl() != url:
            raise ValueError("Resposta HTTP inesperada")
        if resposta.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise ValueError("Conteúdo comprimido não suportado")
        tipo = resposta.headers.get_content_type()
        if tipo not in ("text/csv", "text/plain", "application/octet-stream", "application/csv", "application/vnd.ms-excel"):
            raise ValueError("Resposta não é um CSV: " + tipo)
        declarado = resposta.headers.get("Content-Length")
        tamanho = int(declarado) if declarado is not None else None
        if tamanho is not None and not 0 < tamanho <= limite:
            raise ValueError("Content-Length fora do limite")
        total = 0
        sha = hashlib.sha256()
        with arquivo.open("wb") as saida:
            while True:
                if time.monotonic() >= prazo:
                    raise ValueError("Prazo total da coleta excedido")
                bloco = resposta.read(BLOCO)
                if time.monotonic() >= prazo:
                    raise ValueError("Prazo total da coleta excedido")
                if not bloco:
                    break
                total += len(bloco)
                if total > limite:
                    raise ValueError("Download excede o limite de bytes")
                sha.update(bloco)
                saida.write(bloco)
            if total == 0 or (tamanho is not None and tamanho != total):
                raise ValueError("Download vazio ou incompleto")
            saida.flush()
            os.fsync(saida.fileno())
        # Metadados externos são limitados e apenas descritivos.
        return {"url": url, "bytes": total, "sha256": sha.hexdigest(),
                "acesso_em_utc": datetime.now(timezone.utc).isoformat(),
                "etag": resposta.headers.get("ETag", "")[:512],
                "last_modified": resposta.headers.get("Last-Modified", "")[:128]}


def coletar_mes(mes, destino=Path("dados/coletas"), *, reserva_bytes=RESERVA_DISCO):
    """Publica aquisição íntegra em diretório imutável após validar todo o CSV.

    Uma falha mantém coletas anteriores. Não processa nem publica resultados.
    O argumento de reserva é interno para testes e ambientes administrados.
    """
    url = url_mensal(mes)
    destino = Path(destino)
    if destino.is_symlink():
        raise ValueError("Destino da coleta não pode ser link simbólico")
    destino.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(destino).free < reserva_bytes + PERFIS["mensal"].bytes_arquivo * 2:
        raise ValueError("Espaço livre insuficiente para coleta e snapshot")
    abrir = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context()),
                         SemRedirecionamento()).open
    fd = os.open(destino / ".coleta.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "wb") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as erro:
            raise ValueError("Outra coleta está em execução") from erro
        with tempfile.TemporaryDirectory(prefix=".coleta-", dir=destino) as pasta:
            temporario = Path(pasta)
            arquivo = temporario / "entrada.csv"
            prazo = time.monotonic() + PRAZO
            for tentativa in range(3):
                try:
                    meta = _baixar(url, arquivo, abrir, PERFIS["mensal"].bytes_arquivo, prazo)
                    break
                except (HTTPError, URLError, TimeoutError, socket.timeout) as erro:
                    if isinstance(erro, HTTPError) and erro.code not in (429, 500, 502, 503, 504):
                        raise ValueError(f"INPE respondeu HTTP {erro.code}") from erro
                    if tentativa == 2 or time.monotonic() + 2 ** tentativa >= prazo:
                        raise ValueError("Coleta falhou após tentativas limitadas") from erro
                    time.sleep(2 ** tentativa)
            linhas = 0
            try:
                for linha in ler_csv(arquivo, limites=PERFIS["mensal"], recorte=Recorte(mes),
                                     sha256_esperado=meta["sha256"], bytes_esperados=meta["bytes"]):
                    linhas += 1
                    if linha.categoria == "rejeitada":
                        raise ValueError(f"CSV oficial contém registro inválido na linha {linha.linha}")
            except (UnicodeError, csv.Error) as erro:
                raise ValueError("CSV oficial inválido") from erro
            if not linhas:
                raise ValueError("CSV oficial sem registros; coleta não promovida")
            meta.update(mes=mes, linhas=linhas, versao_coleta=1,
                        fonte="INPE / Programa Queimadas", licenca="CC-BY-SA-4.0")
            # Snapshot com verificação própria; a aquisição fica ao lado, nunca dentro dele.
            pacote = temporario / "pacote"
            pacote.mkdir()
            snap = criar_snapshot(arquivo, pacote / "snapshots", perfil="mensal", reserva_bytes=reserva_bytes)
            if snap.sha256 != meta["sha256"]:
                raise ValueError("Aquisição alterada antes da preservação")
            with (pacote / "aquisicao.json").open("xb") as registro:
                registro.write((json.dumps(meta, ensure_ascii=True, indent=2) + "\n").encode("utf-8"))
                registro.flush()
                os.fsync(registro.fileno())
            final = destino / f"{mes}-{meta['sha256']}"
            if final.exists() or final.is_symlink():
                raise ValueError("Esta aquisição já existe; reutilize seu snapshot")
            os.rename(pacote, final)
    return final / "snapshots" / meta["sha256"]
