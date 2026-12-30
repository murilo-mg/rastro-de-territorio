"""Séries agregadas do arquivo histórico, independentes dos cadernos mensais.

INPE: linhas de detecção por município informado. MapBiomas: centésimos
de hectare, com o valor estadual publicado e o recorte municipal separados.
"""

import csv
import hashlib
import io
import json
import re
from pathlib import Path
from string import Template

from .caderno import _hash_csp
from .territorio import carregar_referencia, MANIFESTO_SHA256

FRONTEND = Path(__file__).with_name("frontend")
INPE_BASE = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/anual/"
MAP_BASE = "https://brasil.mapbiomas.org/wp-content/uploads/sites/3/2026/12/"
MAP_ANUAL = "MAPBIOMAS-BRAZIL-FIRE-ANNUAL_BURNED_AREA_BY_COVERAGE-COLLECTION_11-MULTIPLE_TERRITORIES.zip"
MAP_MENSAL = (
    "MAPBIOMAS-BRAZIL-FIRE-MONTHLY_BURNED_AREAS-COLLECTION_5.1-MULTIPLE_TERRITORIES.zip"
)
ANO_INPE = range(1998, 2026)
ANO_MAP = range(1985, 2026)
PRIMEIRO_ANO_CATALOGO = 2026
LIMITE_ANO = 2100
ARQUIVOS = ("dados.json", "fontes.json", "inpe.csv", "mapbiomas.csv", "index.html")
LINK = '<a href="historico/index.html">Histórico</a>'.encode()
PONTO_LINK = b'<a href="#investigacao">Atlas</a>'


def fontes_urls():
    r = {}
    for ano in ANO_INPE:
        if ano <= 2002:
            parte = f"Brasil_todos_sats/focos_br_todos-sats_{ano}.zip"
        elif ano <= 2024:
            parte = f"EstadosBr_sat_ref/AM/focos_br_am_ref_{ano}.zip"
        else:
            parte = f"Brasil_sat_ref/focos_br_ref_{ano}.zip"
        r[f"{ano}.zip"] = INPE_BASE + parte
    return {
        **r,
        "mapbiomas.zip": MAP_BASE + MAP_ANUAL,
        "mapbiomas_mensal.zip": MAP_BASE + MAP_MENSAL,
    }


def ficha(bruto):
    return {"bytes": len(bruto), "sha256": hashlib.sha256(bruto).hexdigest()}


def json_bytes(obj):
    return (
        json.dumps(
            obj,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode()


def _json_html(obj):
    return (
        json_bytes(obj)
        .decode()
        .strip()
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def _read(path, limite=4 * 1024**2):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limite:
        raise ValueError(f"Arquivo histórico inválido: {path.name}")
    return path.read_bytes()


def validar_fontes(fontes, catalogo_bruto, *, completo=False):
    if (
        fontes.get("versao") != 1
        or fontes.get("referencia_ibge") != MANIFESTO_SHA256
        or fontes.get("catalogo_atual") != ficha(catalogo_bruto)
    ):
        raise ValueError("Fonte histórica incompatível com referência ou catálogo")
    if fontes.get("acesso") != "2026-12-30":
        raise ValueError("Data de aquisição incompatível")
    urls = fontes_urls()
    dados = fontes["arquivos"]
    if set(dados) != set(urls):
        raise ValueError("Arquivos-fonte incompletos")
    for nome, url in urls.items():
        item = dados[nome]
        if (
            item["url"] != url
            or type(item["bytes"]) is not int
            or not 0 < item["bytes"] <= 100 * 1024**2
            or not isinstance(item["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
        ):
            raise ValueError("Identidade da fonte inválida")
    if completo:
        cat = json.loads(catalogo_bruto)
        if fontes.get("meses_catalogo") != meses_catalogo(cat):
            raise ValueError("Proveniência do catálogo histórico incompleta")
        planilhas = fontes["planilhas"]
        esperadas = {
            f"{n}/{t}": (prefixo.removesuffix("MULTIPLE_TERRITORIES.zip") + t + ".xlsm")
            for n, prefixo in (
                ("mapbiomas.zip", MAP_ANUAL),
                ("mapbiomas_mensal.zip", MAP_MENSAL),
            )
            for t in ("STATES", "MUNICIPALITIES")
        }
        if set(planilhas) != set(esperadas):
            raise ValueError("Proveniência das planilhas incompleta")
        for k, membro in esperadas.items():
            f = planilhas[k]
            if (
                f["membro"] != membro
                or type(f["bytes"]) is not int
                or not 0 < f["bytes"] <= 50 * 1024**2
                or not re.fullmatch(r"[0-9a-f]{64}", f["sha256"])
            ):
                raise ValueError("Identidade de planilha inválida")
        if set(fontes["registros_por_satelite"]) != set(map(str, ANO_INPE)):
            raise ValueError("Contabilidade de satélites incompleta")


def meses_catalogo(cat):
    return [
        {
            "mes": r["mes"],
            "snapshot_sha256": r["snapshot_sha256"],
            "execucao_sha256": r["execucao_sha256"],
        }
        for r in cat["resultados"]
        if int(r["mes"][:4]) >= PRIMEIRO_ANO_CATALOGO
    ]


def horizonte(cat):
    ultimo = max(int(r["mes"][:4]) for r in cat["resultados"])
    if not PRIMEIRO_ANO_CATALOGO <= ultimo <= LIMITE_ANO:
        raise ValueError("Horizonte do catálogo fora do intervalo histórico")
    return ultimo


def _linha(valores, n):
    if (
        not isinstance(valores, list)
        or len(valores) != n
        or any(type(x) is not int or not 0 <= x <= 10**12 for x in valores)
    ):
        raise ValueError("Valores históricos inválidos")


def validar_dados(dados, catalogo):
    codigos = list(carregar_referencia().municipios)
    if (
        dados.get("versao") != 1
        or dados.get("codigos") != codigos
        or set(dados) != {"versao", "codigos", "inpe", "mapbiomas"}
    ):
        raise ValueError("Referência histórica inválida")
    inpe, mapa = dados["inpe"], dados["mapbiomas"]
    final = horizonte(catalogo)
    cobertos = {r["mes"] for r in catalogo["resultados"]}
    if set(inpe) != set(map(str, range(1998, final + 1))) or set(mapa) != set(
        map(str, ANO_MAP)
    ):
        raise ValueError("Intervalo histórico incompleto")
    for ano, meses in inpe.items():
        if len(meses) != 12:
            raise ValueError("Calendário INPE inválido")
        for i, row in enumerate(meses):
            falta = (ano == "1998" and i < 5) or (
                int(ano) >= PRIMEIRO_ANO_CATALOGO
                and f"{ano}-{i + 1:02}" not in cobertos
            )
            if falta:
                if row is not None:
                    raise ValueError("Mês sem fonte preenchido")
            else:
                _linha(row, 64)
                if row[0] != sum(row[1:]):
                    raise ValueError("Detecções não conservadas")
    for r in catalogo["resultados"]:
        ano, mes = r["mes"].split("-")
        grupos = {g["codigo"]: g["deteccoes"] for g in r["municipios"]}
        row = inpe[ano][int(mes) - 1]
        esperado = [r["deteccoes"], *[grupos.get(c, 0) for c in codigos]]
        esperado.append(esperado[0] - sum(esperado[1:]))
        if row != esperado:
            raise ValueError(f"Histórico diverge do catálogo em {r['mes']}")
    for ano, serie in mapa.items():
        if set(serie) != {"anual", "mensal"} or len(serie["mensal"]) != 12:
            raise ValueError("Calendário MapBiomas inválido")
        _linha(serie["anual"], 63)
        for row in serie["mensal"]:
            _linha(row, 63)
        # Correspondência entre as duas tabelas independentes da coleção.
        for row in [serie["anual"], *serie["mensal"]]:
            if abs(row[0] - sum(row[1:])) > 32:
                raise ValueError(f"Área estadual diverge da soma municipal em {ano}")
        for i, v in enumerate(serie["anual"]):
            m = sum(r[i] for r in serie["mensal"])
            if abs(m - v) > 7:  # 12 parcelas e total arredondados a 0,01 ha
                raise ValueError(f"Anual e mensal MapBiomas divergem em {ano}/{i}")


def incluir_link(index):
    if index.count(PONTO_LINK) != 1:
        raise ValueError("Ponto de navegação histórico ausente")
    return index.replace(PONTO_LINK, PONTO_LINK + LINK, 1)


def fontes_frontend():
    return tuple(
        (FRONTEND / n).read_text(encoding="utf-8").strip()
        for n in ("historico.css", "historico.js")
    )


def incluir_csp(headers):
    css, js = fontes_frontend()
    return headers.replace(
        "script-src ", f"script-src 'sha256-{_hash_csp(js)}' ", 1
    ).replace("style-src ", f"style-src 'sha256-{_hash_csp(css)}' ", 1)


def renderizar(dados, fontes, mapa):
    css, js = fontes_frontend()
    ref = carregar_referencia().municipios
    geometria = {
        "viewbox": mapa["viewbox"],
        "municipios": {
            c: {k: m[k] for k in ("path", "centro")}
            for c, m in mapa["municipios"].items()
        },
    }
    if set(geometria["municipios"]) != set(ref):
        raise ValueError("Geometria histórica incompleta")
    csp = (
        f"default-src 'none'; script-src 'sha256-{_hash_csp(js)}'; style-src 'sha256-{_hash_csp(css)}'; "
        "img-src data:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
    )
    ico = (FRONTEND / "icone.b64").read_text(encoding="ascii").strip()
    return (
        Template((FRONTEND / "historico.html").read_text(encoding="utf-8"))
        .substitute(
            csp=csp,
            css=css,
            js=js,
            ico=ico,
            ultimo_ano=max(dados["inpe"]),
            dados=_json_html(dados),
            fontes=_json_html(fontes),
            geometria=_json_html(geometria),
            nomes=_json_html(ref),
        )
        .encode()
    )


def exportar_csv(dados, tipo):
    f = io.StringIO(newline="")
    w = csv.writer(f, lineterminator="\n")
    w.writerow(
        [
            "periodo",
            "meses_disponiveis",
            "estado_AM",
            *dados["codigos"],
            *(["sem_codigo"] if tipo == "inpe" else []),
        ]
    )

    def formatar(row):
        return row if tipo == "inpe" else [f"{v // 100}.{v % 100:02}" for v in row]

    for ano, serie in sorted(dados[tipo].items()):
        if tipo == "mapbiomas":
            w.writerow([ano, 12, *formatar(serie["anual"])])
        else:
            validos = [r for r in serie if r is not None]
            total = (
                [sum(r[i] for r in validos) for i in range(64)]
                if validos
                else [""] * 64
            )
            w.writerow([ano, len(validos), *total])
        for mes, r in enumerate(serie if tipo == "inpe" else serie["mensal"], 1):
            if r is not None:
                w.writerow([f"{ano}-{mes:02}", 1, *formatar(r)])
            else:
                w.writerow([f"{ano}-{mes:02}", 0, *([""] * 64)])
    return f.getvalue().encode()


def artefatos(dados, fontes, mapa):
    a = {
        "dados.json": json_bytes(dados),
        "fontes.json": json_bytes(fontes),
        "inpe.csv": exportar_csv(dados, "inpe"),
        "mapbiomas.csv": exportar_csv(dados, "mapbiomas"),
        "index.html": renderizar(dados, fontes, mapa),
    }
    a["manifesto.json"] = json_bytes(
        {"versao": 1, "arquivos": {n: ficha(v) for n, v in a.items()}}
    )
    return a


def verificar(portal):
    portal = Path(portal)
    raiz = portal / "historico"
    if (
        raiz.is_symlink()
        or not raiz.is_dir()
        or {p.name for p in raiz.iterdir()} != set(ARQUIVOS) | {"manifesto.json"}
    ):
        raise ValueError("Arquivos históricos incompletos ou inesperados")
    bruto = _read(portal / "catalogo.json")
    fontes = json.loads(_read(raiz / "fontes.json"))
    dados = json.loads(_read(raiz / "dados.json"))
    validar_fontes(fontes, bruto, completo=True)
    validar_dados(dados, json.loads(bruto))
    for ano, contagens in fontes["registros_por_satelite"].items():
        sats = (
            {"NOAA-12"}
            if ano < "2002"
            else {"NOAA-12", "AQUA_M-T"}
            if ano == "2002"
            else {"AQUA_M-T"}
        )
        if (
            set(contagens) != sats
            or any(type(n) is not int or n < 0 for n in contagens.values())
            or sum(contagens.values())
            != sum(r[0] for r in dados["inpe"][ano] if r is not None)
        ):
            raise ValueError("Contabilidade histórica por satélite divergente")
    mapa = json.loads(_read(portal / "mapa.json"))
    for nome, b in artefatos(dados, fontes, mapa).items():
        if _read(raiz / nome) != b:
            raise ValueError(f"Artefato histórico divergente: {nome}")
    return dados
