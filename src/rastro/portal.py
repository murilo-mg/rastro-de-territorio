"""Portal estático mensal, gerado exclusivamente de resultados verificados."""

import fcntl
import html
import json
import os
import shutil
import tempfile
from pathlib import Path
from string import Template

from .caderno import CSS, JS as CADERNO_JS, FIXTURE_SHA256, _hash_csp, _renderizar
from .coleta import ler_aquisicao
from .exportacao import _artefatos, _csv_bytes, _json_bytes
from .limites import LIMITE_HTML
from .resultado import verificar_resultado
from .territorio import carregar_referencia

LIMITE_PORTAL = 128 * 1024 * 1024
LIMITE_MESES = 120

# Fontes separadas, empacotadas no HTML para consulta offline e CSP por hash.
_FRONTEND = Path(__file__).with_name("frontend")
def _fontes(pasta, scripts):
    return (
        (pasta / "painel.css").read_text(encoding="utf-8").strip(),
        "\n;\n".join((pasta / nome).read_text(encoding="utf-8").strip() for nome in scripts),
        Template((pasta / "painel.html").read_text(encoding="utf-8")),
    )


PORTAL_CSS, JS, PAGINA = _fontes(_FRONTEND, ("modelo.js", "cartografia.js", "sinais.js", "investigacao.js", "painel.js"))
CSS_DIA7, JS_DIA7, PAGINA_DIA7 = _fontes(_FRONTEND / "dia7", ("modelo.js", "cartografia.js", "sinais.js", "painel.js"))
CSS_DIA6, JS_DIA6, PAGINA_DIA6 = _fontes(_FRONTEND / "dia6", ("modelo.js", "cartografia.js", "painel.js"))
CSS_DIA5, JS_DIA5, PAGINA_DIA5 = _fontes(_FRONTEND / "dia5", ("modelo.js", "painel.js"))


def _cabecalhos_cloudflare(*, legado=False, dia5=False, dia6=False, dia7=False, dia8=False):
    js, css = (JS_DIA5, CSS_DIA5) if dia5 else (JS_DIA6, CSS_DIA6) if dia6 else (JS_DIA7, CSS_DIA7) if dia7 else (JS, PORTAL_CSS)
    script_caderno = "" if legado else f" 'sha256-{_hash_csp(CADERNO_JS)}'"
    estilo_caderno = "" if legado else f" 'sha256-{_hash_csp(CSS)}'"
    csp = (f"default-src 'none'; script-src 'sha256-{_hash_csp(js)}'{script_caderno}; "
           f"style-src 'sha256-{_hash_csp(css)}'{estilo_caderno}; connect-src 'none'; "
           "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    if not (dia5 or dia6 or dia7 or dia8):
        csp += "; img-src data:"
    return ("/*\n"
            "  X-Content-Type-Options: nosniff\n"
            "  Referrer-Policy: no-referrer\n"
            "  X-Frame-Options: DENY\n"
            "  Permissions-Policy: camera=(), microphone=(), geolocation=(), usb=()\n"
            "  Cache-Control: public, max-age=300\n"
            f"  Content-Security-Policy: {csp}\n")


_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _mes_legivel(mes):
    return f"{_MESES[int(mes[5:])-1]}/{mes[:4]}"


def _json_html(objeto):
    return (json.dumps(objeto, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def _mapa_resumido(mapa, *, dia5=False, dia6=False, dia7=False):
    if mapa is None:
        return None
    # Somente a malha de apresentação já pública; sem pontos e sem novos dados privados.
    dados = {
        "municipios": mapa["municipios"],
        "viewbox": mapa["viewbox"],
        "edicao_malha": mapa["edicao_malha"],
        "malha_sha256": mapa["malha_sha256"],
    }
    if not dia5:
        q = mapa["qualidade"]
        dados["escala_m_por_unidade"] = q["escala_m_por_unidade"]
        dados["crs_projecao"] = q["crs_projecao"]
        dados["origem_projetada"] = q.get("origem_projetada")
        dados["periodos_espaciais"] = [
            {"mes": p["mes"], "diagnostico": (
                {"espaciais": p["diagnostico"]["espaciais"],
                 "sem_atribuicao": p["diagnostico"]["sem_atribuicao"],
                 "divergencias": p["diagnostico"]["comparacao"].get("divergencia", 0),
                 "sha256": p["diagnostico"]["sha256"]}
                if p["diagnostico"] is not None else None)}
            for p in mapa["periodos"]
        ]
        if not dia6 and mapa.get("h3_resolucao") == 6:
            dados["centros_h3"] = {c: g["centro"] for c, g in mapa["celulas"].items()}
            for p, origem in zip(dados["periodos_espaciais"], mapa["periodos"], strict=True):
                if p["diagnostico"] is not None:
                    p["diagnostico"]["h3"] = origem["diagnostico"]["h3"]
                    if not dia7:
                        d = origem["diagnostico"]
                        p["diagnostico"]["comparacao"] = d["comparacao"]
                        p["diagnostico"]["pares_divergentes"] = d["pares_divergentes"]
                        p["diagnostico"]["distancias"] = d["distancias"]
    return dados


def _pagina(catalogo, *, mapa=None, dia5=False, dia6=False, dia7=False, dia8=False):
    css, js, pagina = (CSS_DIA5, JS_DIA5, PAGINA_DIA5) if dia5 else (CSS_DIA6, JS_DIA6, PAGINA_DIA6) if dia6 else (CSS_DIA7, JS_DIA7, PAGINA_DIA7) if dia7 else (PORTAL_CSS, JS, PAGINA)
    resultados = catalogo["resultados"]
    opcoes = "".join(
        f'<option value="{r["mes"]}">{_mes_legivel(r["mes"])}</option>'
        for r in resultados
    )
    municipios = dict(carregar_referencia().municipios)
    for r in resultados:
        for g in r["municipios"]:
            if g["codigo"] and g["codigo"] not in municipios:
                municipios[g["codigo"]] = "Código não encontrado na DTB 2025"
    selecao = "".join(
        f'<option value="{html.escape(c, quote=True)}">{html.escape(n + " · " + c)}</option>'
        for c, n in sorted(municipios.items(), key=lambda x: (x[1], x[0]))
    )
    selecao += '<option value="@sem_codigo">Sem código (grupo não territorial)</option>'
    linhas = []
    for r in resultados:
        h = r["execucao_sha256"]
        mes = r["mes"]
        base = f"resultados/{h}"
        links = [
            f'<a download href="{base}/por_municipio.csv">CSV municipal</a>',
            f'<a download href="{base}/por_dia.csv">CSV diário</a>',
            f'<a download href="{base}/manifesto.json">Manifesto</a>',
        ]
        if r["matriz_disponivel"]:
            links.append(f'<a download href="{base}/por_municipio_dia.csv">CSV município × dia</a>')
        aquisicao = r["aquisicao"]
        if r["sintetico"]:
            entrada = "Sintética · teste"
        elif aquisicao:
            entrada = "Coleta INPE registrada, " + html.escape(aquisicao["acesso_em_utc"][:10])
        else:
            entrada = "Entrada local · origem a conferir"
        linhas.append(
            f'<tr data-mes="{mes}"><th scope="row" data-label="Mês UTC">{_mes_legivel(mes)}</th>'
            f'<td data-label="Detecções" class="num contagem">{r["deteccoes"]}</td>'
            f'<td data-label="Entrada" class="entrada">{entrada}</td>'
            f'<td data-label="Explorar e baixar"><div class="acoes-arquivo">'
            f'<a href="cadernos/{h}.html" aria-label="Abrir caderno de {mes}">Caderno</a>'
            f'<details><summary>Baixar</summary><div class="links-download">{" ".join(links)}</div></details>'
            '</div></td></tr>'
        )
    csp = (f"default-src 'none'; script-src 'sha256-{_hash_csp(js)}'; "
           f"style-src 'sha256-{_hash_csp(css)}'; connect-src 'none'; "
           "object-src 'none'; base-uri 'none'; form-action 'none'")
    link_mapa = ('<a id="link-mapa" href="mapa.html">Explorar mapa territorial e diagnóstico espacial</a>'
                 if mapa is not None else "")
    icone = ""
    if not (dia5 or dia6 or dia7 or dia8):
        csp += "; img-src data:"
        png = (_FRONTEND / "icone.b64").read_text(encoding="ascii").strip()
        icone = f'<link rel="icon" type="image/png" sizes="48x48" href="data:image/png;base64,{png}">\n'
    return pagina.substitute(
        icone=icone,
        css=css, js=js, csp=html.escape(csp, quote=True),
        dados=_json_html(catalogo), dados_mapa=_json_html(_mapa_resumido(mapa, dia5=dia5, dia6=dia6, dia7=dia7)),
        n_meses="1 mês disponível" if len(resultados) == 1 else f"{len(resultados)} meses disponíveis", meses=opcoes, municipios=selecao,
        linhas="".join(linhas), link_mapa=link_mapa,
        periodo=(_mes_legivel(resultados[0]["mes"]) if len(resultados) == 1 else
                 f"{_mes_legivel(resultados[0]['mes'])} a {_mes_legivel(resultados[-1]['mes'])}"),
        total=format(sum(r["deteccoes"] for r in resultados), ",").replace(",", "."),
    ).encode("utf-8")

def gerar_portal(diretorios, destino, *, aquisicoes=()):
    """Gera pacote estático completo, sem sobrescrever destinos existentes.

    Os CSVs são reconstruídos dos objetos verificados, evitando copiar um arquivo
    fonte alterado entre verificação e publicação. Nunca inclui CSVs originais.
    """
    diretorios = list(diretorios)
    if not 1 <= len(diretorios) <= LIMITE_MESES:
        raise ValueError("Informe entre 1 e 120 resultados mensais")
    registros = {}
    for caminho in aquisicoes:
        meta = ler_aquisicao(caminho)
        chave = (meta["mes"], meta["sha256"])
        if chave in registros:
            raise ValueError("Registro de aquisição duplicado")
        registros[chave] = meta
    destino = Path(destino)
    if destino.exists() or destino.is_symlink():
        raise ValueError("Destino do portal já existe; escolha uma pasta nova")
    for origem in diretorios:
        if destino.resolve().is_relative_to(Path(origem).resolve()):
            raise ValueError("Salve o portal fora dos resultados")
    destino.parent.mkdir(parents=True, exist_ok=True)
    trava = destino.parent / ".rastro-portal.lock"
    with os.fdopen(os.open(trava, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600), "wb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as erro:
            raise ValueError("Outro portal está sendo gerado nesta pasta") from erro
        temporario = Path(tempfile.mkdtemp(prefix=".rastro-portal-", dir=destino.parent))
        total = 0
        def escrever(relativo, conteudo):
            nonlocal total
            total += len(conteudo)
            if total > LIMITE_PORTAL:
                raise ValueError("Portal excede o limite de 128 MiB")
            if str(relativo).endswith(".html") and len(conteudo) > LIMITE_HTML:
                raise ValueError("Página excede o limite de 32 MiB")
            arquivo = temporario / relativo
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            with arquivo.open("xb") as f:
                f.write(conteudo)
                f.flush()
                os.fsync(f.fileno())
        try:
            resultados = []
            usados = set()
            meses = set()
            for origem in diretorios:
                v = verificar_resultado(origem)
                r = v.execucao
                mes = r.manifesto["recorte"]["inicio_inclusive"][:7]
                if mes in meses:
                    raise ValueError(f"Há mais de um resultado para {mes}; escolha uma revisão")
                meses.add(mes)
                h = r.execucao_sha256
                chave = (mes, r.snapshot_sha256)
                aquisicao = registros.get(chave)
                if aquisicao is not None:
                    if aquisicao["bytes"] != r.manifesto["snapshot"]["bytes"]:
                        raise ValueError("Tamanho da aquisição diverge do snapshot")
                    usados.add(chave)
                for nome, conteudo in _artefatos(r).items():
                    escrever(f"resultados/{h}/{nome}", conteudo)
                escrever(f"resultados/{h}/contexto.json", _json_bytes(v.contexto))
                escrever(f"cadernos/{h}.html", _renderizar(v))
                resultados.append({
                    "mes": mes, "execucao_sha256": h, "snapshot_sha256": r.snapshot_sha256,
                    "recorte": r.manifesto["recorte"], "deteccoes": r.resumo["selecionadas"],
                    "sintetico": r.snapshot_sha256 == FIXTURE_SHA256,
                    "aquisicao": ({"url": aquisicao["url"], "acesso_em_utc": aquisicao["acesso_em_utc"],
                                   "sha256": aquisicao["sha256"], "bytes": aquisicao["bytes"],
                                   "fonte": aquisicao["fonte"]} if aquisicao else None),
                    "cobertura": "desconhecida",
                    "origem": "coleta_registrada" if aquisicao else "entrada_local",
                    "primeira_exportacao_em_utc": v.contexto["primeira_exportacao_em_utc"],
                    "matriz_disponivel": "por_municipio_dia_utc" in r.agregacoes,
                    "municipios": [{"codigo": g["municipio_id"], "deteccoes": g["deteccoes"]}
                                   for g in r.agregacoes["por_municipio"]],
                    "dias": [[d["dia_utc"], d["deteccoes"]]
                             for d in r.agregacoes["por_dia_utc"]],
                    "municipios_diarios": ([
                        {"codigo": g["municipio_id"], "valores": g["deteccoes_por_dia"]}
                        for g in r.agregacoes["por_municipio_dia_utc"]
                    ] if "por_municipio_dia_utc" in r.agregacoes else []),
                })
            if usados != set(registros):
                raise ValueError("Registro de aquisição sem resultado correspondente")
            resultados.sort(key=lambda r: r["mes"])
            referencia = carregar_referencia().municipios
            catalogo = {"versao_portal": 4,
                        "referencia_municipal": [{"municipio_id": codigo, "nome": nome}
                                                for codigo, nome in referencia.items()],
                        "resultados": resultados}
            escrever("catalogo.json", _json_bytes(catalogo))
            escrever("_headers", _cabecalhos_cloudflare().encode("utf-8"))
            escrever("resumo_mensal.csv", _csv_bytes(
                ["mes_utc", "deteccoes", "cobertura", "snapshot_sha256", "execucao_sha256"],
                ((r["mes"], r["deteccoes"], r["cobertura"], r["snapshot_sha256"], r["execucao_sha256"])
                 for r in resultados)))
            escrever("index.html", _pagina(catalogo))
            # A trava coordena escritores do projeto. Destinos preexistentes são preservados.
            if destino.exists() or destino.is_symlink():
                raise ValueError("Destino do portal já existe")
            os.rename(temporario, destino)
        finally:
            if temporario.exists():
                shutil.rmtree(temporario)
    return destino / "index.html"
