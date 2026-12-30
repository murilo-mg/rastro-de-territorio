"""Verificação dos artefatos públicos com a biblioteca padrão, sem recalcular geometria."""

import hashlib
from pathlib import Path

from ..caderno import FIXTURE_SHA256, _renderizar
from ..exportacao import _csv_bytes
from ..portal import LIMITE_MESES, LIMITE_PORTAL, _cabecalhos_cloudflare, _pagina
from ..portal_legado import _cabecalhos_cloudflare as _cabecalhos_anteriores
from ..portal_legado import _pagina as _pagina_anterior
from ..resultado import _json_estrito, _ler_regular, verificar_resultado
from ..territorio import carregar_referencia
from .formato import RADIOS, identidade
from .mapa_html import MAP_CSS, MAP_JS, renderizar

LIMITE_MAPA = 8 * 1024**2
ARQUIVOS = ("mapa.html", "mapa.json")
CATEGORIAS_COMPARACAO = frozenset({
    "correspondencia", "divergencia", "nao_comparavel", "ambiguo_fronteira",
    "indeterminado_topologia", "origem_ausente", "origem_nao_reconhecida",
})
LINK_MAPA = (
    '<p><a href="mapa.html">Explorar mapa territorial e diagnóstico espacial</a></p>'
)


def _hash(bruto):
    return hashlib.sha256(bruto).hexdigest()


def _index(catalogo, dados, *, dia5=False, dia6=False, dia7=False, dia8=False):
    return _pagina(catalogo, mapa=dados, dia5=dia5, dia6=dia6, dia7=dia7, dia8=dia8)


def _index_anterior(catalogo):
    base = _pagina_anterior(catalogo)
    resultado = base.replace(
        b'</p></div>\n<div class="carimbo">',
        b"</p>" + LINK_MAPA.encode() + b'</div>\n<div class="carimbo">',
        1,
    )
    if resultado == base:
        raise ValueError("Ponto de integração do mapa não encontrado no portal")
    return resultado


def _headers(*, anterior=False, dia5=False, dia6=False, dia7=False, dia8=False):
    from ..caderno import _hash_csp

    return (
        (
            _cabecalhos_anteriores()
            if anterior
            else _cabecalhos_cloudflare(dia5=dia5, dia6=dia6, dia7=dia7, dia8=dia8)
        )
        .replace("script-src ", f"script-src 'sha256-{_hash_csp(MAP_JS)}' ", 1)
        .replace("style-src ", f"style-src 'sha256-{_hash_csp(MAP_CSS)}' ", 1)
    )


def _regular(pasta, nome, limite=LIMITE_MAPA):
    return _ler_regular(Path(pasta) / nome, limite)


def _catalogo(portal, *, integrado=False):
    """Vincula os números do catálogo a cada exportação, não apenas ao JSON público."""
    portal = Path(portal)
    if portal.is_symlink() or not portal.is_dir():
        raise ValueError("Portal inválido")
    esperados = {
        "index.html",
        "_headers",
        "catalogo.json",
        "resumo_mensal.csv",
        "resultados",
        "cadernos",
    }
    tem_historico = integrado and ((portal / "historico").exists() or (portal / "historico").is_symlink())
    if tem_historico:
        esperados.add("historico")
    if integrado:
        esperados.update({*ARQUIVOS, "mapa-manifesto.json"})
    if {p.name for p in portal.iterdir()} != esperados:
        raise ValueError("Arquivos inesperados ou ausentes na raiz do portal")
    catalogo = _json_estrito(_regular(portal, "catalogo.json", LIMITE_PORTAL))
    ref = carregar_referencia().municipios
    if (
        catalogo.get("versao_portal") != 4
        or catalogo.get("referencia_municipal")
        != [{"municipio_id": c, "nome": n} for c, n in ref.items()]
        or not 0 < len(catalogo.get("resultados", [])) <= LIMITE_MESES
    ):
        raise ValueError("Catálogo incompatível")
    index = _regular(portal, "index.html", LIMITE_PORTAL)
    headers = _regular(portal, "_headers")
    if tem_historico:
        from .. import historico

        dados = _json_estrito(_regular(portal, "mapa.json"))
        valido = (headers == historico.incluir_csp(_headers()).encode()
                  and index == historico.incluir_link(_index(catalogo, dados)))
        historico.verificar(portal)
    elif integrado:
        if headers == _headers(anterior=True).encode():
            valido = index == _index_anterior(catalogo)
        elif headers in {
            _headers().encode(),
            _headers(dia8=True).encode(),
            _headers(dia5=True).encode(),
            _headers(dia6=True).encode(),
            _headers(dia7=True).encode(),
        }:
            try:
                dados = _json_estrito(_regular(portal, "mapa.json"))
                valido = index == _index(
                    catalogo,
                    dados,
                    dia5=headers == _headers(dia5=True).encode(),
                    dia6=headers == _headers(dia6=True).encode(),
                    dia8=headers == _headers(dia8=True).encode(),
                    dia7=headers == _headers(dia7=True).encode(),
                )
            except (KeyError, TypeError, AttributeError) as erro:
                raise ValueError("Geometria integrada incompatível") from erro
        else:
            valido = False
    elif headers in {
        _cabecalhos_anteriores().encode(),
        _cabecalhos_anteriores(legado=True).encode(),
    }:
        valido = index == _pagina_anterior(catalogo)
    elif headers in {
        _cabecalhos_cloudflare(dia8=True).encode(),
        _cabecalhos_cloudflare(dia8=True, legado=True).encode(),
    }:
        valido = index == _pagina(catalogo, dia8=True)
    elif headers in {
        _cabecalhos_cloudflare(dia7=True).encode(),
        _cabecalhos_cloudflare(dia7=True, legado=True).encode(),
    }:
        valido = index == _pagina(catalogo, dia7=True)
    elif headers in {
        _cabecalhos_cloudflare(dia6=True).encode(),
        _cabecalhos_cloudflare(dia6=True, legado=True).encode(),
    }:
        valido = index == _pagina(catalogo, dia6=True)
    elif headers in {
        _cabecalhos_cloudflare(dia5=True).encode(),
        _cabecalhos_cloudflare(dia5=True, legado=True).encode(),
    }:
        valido = index == _pagina(catalogo, dia5=True)
    else:
        valido = headers in {
            _cabecalhos_cloudflare().encode(),
            _cabecalhos_cloudflare(legado=True).encode(),
        } and index == _pagina(catalogo)
    if not valido:
        raise ValueError("Index ou cabeçalhos não correspondem ao catálogo")
    meses = {}
    raiz = portal / "resultados"
    cadernos = portal / "cadernos"
    if any(p.is_symlink() or not p.is_dir() for p in (raiz, cadernos)):
        raise ValueError("Diretório de resultados/cadernos inválido")
    for r in catalogo["resultados"]:
        h = r["execucao_sha256"]
        if (
            not isinstance(h, str)
            or len(h) != 64
            or any(c not in "0123456789abcdef" for c in h)
        ):
            raise ValueError("Identidade inválida no catálogo")
        verificado = verificar_resultado(raiz / h)
        e = verificado.execucao
        mes = e.manifesto["recorte"]["inicio_inclusive"][:7]
        grupos = [
            {"codigo": g["municipio_id"], "deteccoes": g["deteccoes"]}
            for g in e.agregacoes["por_municipio"]
        ]
        esperado = {
            "mes": mes,
            "execucao_sha256": e.execucao_sha256,
            "snapshot_sha256": e.snapshot_sha256,
            "recorte": e.manifesto["recorte"],
            "deteccoes": e.resumo["selecionadas"],
            "municipios": grupos,
            "dias": [
                [d["dia_utc"], d["deteccoes"]] for d in e.agregacoes["por_dia_utc"]
            ],
            "sintetico": e.snapshot_sha256 == FIXTURE_SHA256,
            "cobertura": "desconhecida",
            "matriz_disponivel": "por_municipio_dia_utc" in e.agregacoes,
            "municipios_diarios": [
                {"codigo": g["municipio_id"], "valores": g["deteccoes_por_dia"]}
                for g in e.agregacoes.get("por_municipio_dia_utc", [])
            ],
        }
        # Em Python, True == 1 e False == 0. A comparação serializada preserva o tipo.
        if mes in meses or identidade({k: r.get(k) for k in esperado}) != identidade(
            esperado
        ):
            raise ValueError("Catálogo não corresponde à execução verificada")
        if _regular(cadernos, h + ".html", 25 * 1024**2) != _renderizar(verificado):
            raise ValueError("Caderno não corresponde à execução verificada")
        meses[mes] = (r, e)
    if list(meses) != sorted(meses):
        raise ValueError("Meses fora de ordem")
    hashes = {r["execucao_sha256"] for r, _ in meses.values()}
    if (
        {p.name for p in raiz.iterdir()} != hashes
        or {p.name for p in cadernos.iterdir()} != {h + ".html" for h in hashes}
        or _regular(portal, "resumo_mensal.csv")
        != _csv_bytes(
            ["mes_utc", "deteccoes", "cobertura", "snapshot_sha256", "execucao_sha256"],
            (
                (
                    r["mes"],
                    r["deteccoes"],
                    r["cobertura"],
                    r["snapshot_sha256"],
                    r["execucao_sha256"],
                )
                for r, _ in meses.values()
            ),
        )
    ):
        raise ValueError("Conteúdo do portal não corresponde ao catálogo")
    return catalogo, meses, ref


def _natural(n):
    return type(n) is int and n >= 0


def conferir_conteudo(portal):
    _, meses, ref = _catalogo(portal, integrado=True)
    meta = _json_estrito(_regular(portal, "mapa-manifesto.json", 128 * 1024))
    if set(meta) != {
        "versao",
        "tipo",
        "catalogo_sha256",
        "malha_sha256",
        "arquivos",
        "sha256",
    }:
        raise ValueError("Manifesto do mapa inválido")
    if (
        meta["versao"] != 1
        or meta["tipo"] != "publicacao_cartografica"
        or identidade({k: v for k, v in meta.items() if k != "sha256"})
        != meta["sha256"]
        or set(meta["arquivos"]) != set(ARQUIVOS)
    ):
        raise ValueError("Identidade do mapa divergente")
    arquivos = {}
    for nome in ARQUIVOS:
        b = _regular(portal, nome)
        if {"sha256": _hash(b), "bytes": len(b)} != meta["arquivos"][nome]:
            raise ValueError("Hash ou tamanho do mapa divergente")
        arquivos[nome] = b
    dados = _json_estrito(arquivos["mapa.json"])
    if (
        dados["versao"] != 1
        or dados["h3_resolucao"] != 6
        or dados["malha_sha256"] != meta["malha_sha256"]
        or dados["catalogo_sha256"] != meta["catalogo_sha256"]
        or dados["catalogo_sha256"]
        != _hash(_regular(portal, "catalogo.json", LIMITE_PORTAL))
        or {c: m["nome"] for c, m in dados["municipios"].items()} != ref
        or [p["mes"] for p in dados["periodos"]] != list(meses)
        or arquivos["mapa.html"] != renderizar(dados)
    ):
        raise ValueError("Mapa não corresponde à publicação")
    for p in dados["periodos"]:
        r, _ = meses[p["mes"]]
        grupos = {g["codigo"]: g["deteccoes"] for g in r["municipios"]}
        if (
            p["execucao_sha256"] != r["execucao_sha256"]
            or p["snapshot_sha256"] != r["snapshot_sha256"]
            or p["total"] != r["deteccoes"]
            or p["sintetico"] is not r["sintetico"]
            or p["inpe"] != {c: grupos.get(c, 0) for c in ref}
            or p["sem_codigo_reconhecido"] != p["total"] - sum(p["inpe"].values())
        ):
            raise ValueError("Contagens do mapa não correspondem ao catálogo")
        d = p["diagnostico"]
        if d is not None:
            if (
                not set(d["espaciais"]) <= set(ref)
                or not set(d["comparacao"]) <= CATEGORIAS_COMPARACAO
                or len({(a, b) for a, b, _ in d["pares_divergentes"]}) != len(d["pares_divergentes"])
                or not all(
                    _natural(v)
                    for v in (
                        *d["comparacao"].values(),
                        *d["topologia"].values(),
                        *d["espaciais"].values(),
                        d["sem_atribuicao"],
                    )
                )
                or not all(type(v) is int and v > 0 for _, v in d["h3"])
                or not all(
                    a in ref and b in ref and a != b and type(v) is int and v > 0
                    for a, b, v in d["pares_divergentes"]
                )
                or sum(d["comparacao"].values()) != p["total"]
                or sum(d["topologia"].values()) != p["total"]
                or sum(v for _, v in d["h3"]) != p["total"]
                or len({c for c, _ in d["h3"]}) != len(d["h3"])
                or not {c for c, _ in d["h3"]} <= set(dados["celulas"])
                or sum(d["espaciais"].values()) + d["sem_atribuicao"] != p["total"]
                or sum(v for _, _, v in d["pares_divergentes"])
                != d["comparacao"].get("divergencia", 0)
            ):
                raise ValueError("Somas espaciais do mapa divergentes")
            # Os pares são direcionados, não podem superar a contagem em cada origem/destino.
            saidas, entradas = {}, {}
            for a, b, v in d["pares_divergentes"]:
                saidas[a] = saidas.get(a, 0) + v
                entradas[b] = entradas.get(b, 0) + v
            if any(v > p["inpe"][a] for a, v in saidas.items()) or any(
                v > d["espaciais"].get(b, 0) for b, v in entradas.items()
            ):
                raise ValueError("Pares territoriais incompatíveis com as contagens")
            if d["distancias"] is not None:
                raios = d["distancias"]["ate_m"]
                if set(raios) != {str(r) for r in RADIOS}:
                    raise ValueError("Raios exploratórios inválidos")
                valores = [raios[str(r)] for r in RADIOS]
                if (
                    not all(_natural(v) for v in valores)
                    or valores != sorted(valores)
                    or max(valores) > d["comparacao"].get("divergencia", 0)
                ):
                    raise ValueError("Contagens cumulativas de distâncias inválidas")
    return meta, dados
