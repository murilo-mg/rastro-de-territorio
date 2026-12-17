"""API opcional de leitura: carrega somente exportações verificadas na partida."""

import hashlib
import re
import time
from collections import OrderedDict
from threading import Lock

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .exportacao import _artefatos, _json_bytes
from .portal import LIMITE_MESES, LIMITE_PORTAL
from .resultado import verificar_resultado
from .territorio import carregar_referencia, normalizar_nome

CABECALHOS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}


class LimiteRequisicoes:
    """Janela fixa por conexão/IP real; memória e taxa global limitadas por processo."""

    def __init__(self, por_minuto=120, global_por_minuto=1200):
        self.por_minuto = por_minuto
        self.global_por_minuto = global_por_minuto
        self.inicio = time.monotonic()
        self.clientes = OrderedDict()
        self.total = 0
        self.lock = Lock()

    def aceitar(self, cliente):
        with self.lock:
            if time.monotonic() - self.inicio >= 60:
                self.inicio = time.monotonic()
                self.clientes.clear()
                self.total = 0
            if self.total >= self.global_por_minuto:
                return False
            # Não descarta entradas vivas, impedindo contornar a quota por expulsão.
            if cliente not in self.clientes and len(self.clientes) >= 4096:
                return False
            usados = self.clientes.get(cliente, 0)
            if usados >= self.por_minuto:
                return False
            self.clientes[cliente] = usados + 1
            self.total += 1
            return True


def criar_app(diretorios, *, hosts=("127.0.0.1", "localhost"), por_minuto=120):
    """Falha na partida se qualquer resultado for inválido ou o mês se repetir."""
    diretorios = list(diretorios)
    if not 1 <= len(diretorios) <= LIMITE_MESES:
        raise ValueError("Informe entre 1 e 120 resultados")
    if not hosts or any(not re.fullmatch(r"[A-Za-z0-9.-]+", host) for host in hosts):
        raise ValueError("Hosts devem ser nomes explícitos, sem protocolo, porta ou curingas")
    if type(por_minuto) is not int or not 1 <= por_minuto <= 1200:
        raise ValueError("Limite por minuto deve estar entre 1 e 1200")
    meses = {}
    total_bytes = 0
    for diretorio in diretorios:
        v = verificar_resultado(diretorio)
        r = v.execucao
        mes = r.manifesto["recorte"]["inicio_inclusive"][:7]
        if mes in meses:
            raise ValueError(f"Há duas revisões de {mes}; escolha uma")
        artefatos = _artefatos(r)
        total_bytes += sum(map(len, artefatos.values()))
        if total_bytes > LIMITE_PORTAL:
            raise ValueError("Resultados da API excedem 128 MiB serializados")
        meses[mes] = (r, artefatos)
    referencia = carregar_referencia().municipios
    app = FastAPI(title="Rastro de Território", version="0.2.0", docs_url=None, redoc_url=None,
                  description="Consulta pública de agregados verificados. Detecções não são incêndios nem área queimada. Cobertura observacional desconhecida.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts), www_redirect=False)
    limite = LimiteRequisicoes(por_minuto)

    @app.middleware("http")
    async def proteger(request, call_next):
        # Usa o scope ASGI; nenhum caminho, URL ou proxy fornecido pelo cliente vira arquivo.
        if request.method not in ("GET", "HEAD"):
            resposta = JSONResponse({"detail": "API somente leitura"}, 405, headers={"Allow": "GET, HEAD"})
        elif len(request.scope.get("raw_path", b"")) + len(request.scope.get("query_string", b"")) > 2048:
            resposta = JSONResponse({"detail": "URL excede o limite"}, 414)
        elif request.headers.get("content-length", "0") != "0" or "transfer-encoding" in request.headers:
            resposta = JSONResponse({"detail": "Corpo de requisição não permitido"}, 413)
        elif not limite.aceitar(request.client.host if request.client else "desconhecido"):
            resposta = JSONResponse({"detail": "Limite de consultas atingido"}, 429, headers={"Retry-After": "60"})
        else:
            resposta = await call_next(request)
        for nome, valor in CABECALHOS.items():
            if nome not in resposta.headers:
                resposta.headers[nome] = valor
        return resposta

    @app.exception_handler(Exception)
    async def erro_interno(request, exc):
        return JSONResponse({"detail": "Falha interna na consulta"}, 500, headers=CABECALHOS)

    def obter(mes):
        if mes not in meses:
            raise HTTPException(404, "Mês indisponível")
        return meses[mes]

    def responder(request, conteudo, media_type="application/json", download=None):
        corpo = conteudo if isinstance(conteudo, bytes) else _json_bytes(conteudo)
        etag = '"' + hashlib.sha256(corpo).hexdigest() + '"'
        headers = {"ETag": etag, "Cache-Control": "public, max-age=60, must-revalidate"}
        if download:
            headers["Content-Disposition"] = f'attachment; filename="{download}"'
        tags = [x.strip().removeprefix("W/") for x in request.headers.get("if-none-match", "").split(",")]
        if etag in tags or "*" in tags:
            return Response(status_code=304, headers=headers)
        headers["Content-Length"] = str(len(corpo))
        return Response(b"" if request.method == "HEAD" else corpo, media_type=media_type, headers=headers)

    @app.get("/healthz")
    def saude():
        return {"status": "ok", "meses": len(meses)}

    @app.head("/v1/periodos", include_in_schema=False)
    @app.get("/v1/periodos")
    def periodos(request: Request):
        return responder(request, {"cobertura": "desconhecida", "periodos": [
            {"mes": mes, "deteccoes": r.resumo["selecionadas"], "execucao_sha256": r.execucao_sha256,
             "snapshot_sha256": r.snapshot_sha256, "recorte": r.manifesto["recorte"]}
            for mes, (r, _) in sorted(meses.items())]})

    @app.head("/v1/municipios", include_in_schema=False)
    @app.get("/v1/municipios")
    def municipios(request: Request):
        return responder(request, {"referencia": "IBGE DTB 2025; conferência cadastral, não espacial",
                                   "municipios": [{"municipio_id": c, "nome": n} for c, n in referencia.items()]})

    @app.head("/v1/serie", include_in_schema=False)
    @app.get("/v1/serie")
    def serie_intervalo(request: Request,
                        inicio: str = Query(..., pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$"),
                        fim: str = Query(..., pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$"),
                        municipio_id: str | None = Query(None, pattern=r"^(13[0-9]{5}|sem_codigo)$")):
        """Série mensal no intervalo; meses sem resultado são listados, nunca zerados."""
        ano_i, mes_i = map(int, inicio.split("-"))
        ano_f, mes_f = map(int, fim.split("-"))
        indice_i, indice_f = ano_i * 12 + mes_i, ano_f * 12 + mes_f
        quantidade = indice_f - indice_i + 1
        if quantidade < 1:
            raise HTTPException(422, "O mês final precisa ser igual ou posterior ao inicial")
        if quantidade > LIMITE_MESES:
            raise HTTPException(422, f"Intervalo limitado a {LIMITE_MESES} meses")
        if municipio_id and municipio_id != "sem_codigo" and municipio_id not in referencia:
            raise HTTPException(404, "Código não consta da referência municipal")
        pontos, ausentes = [], []
        for indice in range(indice_i, indice_f + 1):
            ano, numero_mes = divmod(indice - 1, 12)
            mes = f"{ano:04d}-{numero_mes + 1:02d}"
            if mes not in meses:
                ausentes.append(mes)
                continue
            r, _ = meses[mes]
            if municipio_id is None:
                contagem = r.resumo["selecionadas"]
            else:
                codigo = None if municipio_id == "sem_codigo" else municipio_id
                grupo = next((g for g in r.agregacoes["por_municipio"]
                              if g["municipio_id"] == codigo), None)
                contagem = grupo["deteccoes"] if grupo else 0
            pontos.append({"mes": mes, "deteccoes": contagem,
                           "execucao_sha256": r.execucao_sha256,
                           "snapshot_sha256": r.snapshot_sha256})
        return responder(request, {"granularidade": "mes", "municipio_id": municipio_id,
                                   "inicio": inicio, "fim": fim, "cobertura": "desconhecida",
                                   "aviso": "Zero significa ausência de registros; meses sem execução não são imputados.",
                                   "meses_disponiveis": pontos, "meses_sem_resultado": ausentes})

    @app.head("/v1/meses/{mes}/municipios", include_in_schema=False)
    @app.get("/v1/meses/{mes}/municipios")
    def ranking(request: Request, mes: str, limite: int = Query(50, ge=1, le=100),
                offset: int = Query(0, ge=0, le=10000), busca: str = Query("", max_length=100)):
        r, _ = obter(mes)
        termo = normalizar_nome(busca)
        grupos = [g for g in r.agregacoes["por_municipio"] if termo in normalizar_nome(
            " ".join([g["municipio_id"] or "sem codigo", referencia.get(g["municipio_id"], ""), *g["nomes"]]))]
        grupos.sort(key=lambda g: (-g["deteccoes"], g["municipio_id"] or "~"))
        return responder(request, {"mes": mes, "total_grupos": len(grupos), "offset": offset, "limite": limite,
                                   "cobertura": "desconhecida", "grupos": grupos[offset:offset + limite]})

    @app.head("/v1/meses/{mes}/serie", include_in_schema=False)
    @app.get("/v1/meses/{mes}/serie")
    def serie(request: Request, mes: str, municipio_id: str | None = Query(None, pattern=r"^(13[0-9]{5}|sem_codigo)$")):
        r, _ = obter(mes)
        dias = r.agregacoes["por_dia_utc"]
        if municipio_id is None:
            valores = [d["deteccoes"] for d in dias]
        else:
            codigo = None if municipio_id == "sem_codigo" else municipio_id
            matriz = r.agregacoes.get("por_municipio_dia_utc")
            if matriz is None:
                raise HTTPException(409, "Resultado histórico sem matriz municipal; reexecute o snapshot")
            grupos = {g["municipio_id"]: g["deteccoes_por_dia"] for g in matriz}
            if codigo not in grupos and codigo not in referencia:
                raise HTTPException(404, "Código não consta da referência nem do resultado")
            valores = grupos.get(codigo, [0] * len(dias))
        return responder(request, {"mes": mes, "municipio_id": municipio_id, "cobertura": "desconhecida",
                                   "aviso": "Zero significa ausência de registros, não ausência de fogo. Série diária descritiva.",
                                   "dias": [{"dia_utc": d["dia_utc"], "deteccoes": n} for d, n in zip(dias, valores)]})

    @app.head("/v1/meses/{mes}/downloads/{arquivo}", include_in_schema=False)
    @app.get("/v1/meses/{mes}/downloads/{arquivo}")
    def download(request: Request, mes: str, arquivo: str):
        _, artefatos = obter(mes)
        if arquivo not in artefatos:
            raise HTTPException(404, "Arquivo indisponível")
        return responder(request, artefatos[arquivo], "text/csv" if arquivo.endswith(".csv") else "application/json", arquivo)

    return app
