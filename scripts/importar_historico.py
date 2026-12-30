"""Importa as duas coleções oficiais em uma publicação compacta e auditável."""

import argparse
import csv
import hashlib
import io
import json
import math
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

from rastro.historico import (
    ANO_INPE,
    ANO_MAP,
    MAP_ANUAL,
    MAP_MENSAL,
    artefatos,
    ficha,
    fontes_urls,
    incluir_csp,
    incluir_link,
    json_bytes,
    validar_dados,
    validar_fontes,
    horizonte,
    meses_catalogo,
)
from rastro.geo.conferencia import _headers, _index
from rastro.territorio import MANIFESTO_SHA256, carregar_referencia, normalizar_nome

REF = carregar_referencia().municipios
CODIGOS = list(REF)
NOMES = {normalizar_nome(v): i + 1 for i, v in enumerate(REF.values())}
MESES = (
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)
CLASSES = {3, 4, 6, 11, 12, 15, 20, 21, 25, 29, 39, 41}


def identidade(path):
    with path.open("rb") as f:
        return {
            "bytes": path.stat().st_size,
            "sha256": hashlib.file_digest(f, "sha256").hexdigest(),
        }


def baixar(raiz, nome, url):
    p = raiz / nome
    if not p.exists():
        tmp = p.with_suffix(".part")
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
                "--max-filesize",
                str(100 * 1024**2),
                "-o",
                str(tmp),
                url,
            ],
            check=True,
        )
        tmp.replace(p)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 100 * 1024**2:
        raise ValueError("Fonte inválida")
    return p


def csv_inpe(path, ano):
    meses = [[0] * 64 for _ in range(12)]
    if ano == 1998:
        meses[:5] = [None] * 5
    unicos = set()
    fontes = defaultdict(int)
    with ZipFile(path) as z:
        if len(z.infolist()) != 1 or z.infolist()[0].file_size > 512 * 1024**2:
            raise ValueError("ZIP INPE inesperado")
        with z.open(z.infolist()[0]) as f:
            reader = csv.DictReader(
                io.TextIOWrapper(f, encoding="utf-8-sig"), skipinitialspace=True
            )
            cols = set(reader.fieldnames or [])
            antigas = {
                "latitude",
                "longitude",
                "satelite",
                "pais",
                "estado",
                "municipio",
                "data_pas",
            }
            novas = {
                "lat",
                "lon",
                "id_bdq",
                "foco_id",
                "pais",
                "estado",
                "municipio",
                "data_pas",
            }
            if not (antigas if ano <= 2002 else novas) <= cols:
                raise ValueError(f"Cabeçalho INPE incompatível: {ano}")
            for r in reader:
                if None in r or None in r.values():
                    raise ValueError("Registro incompleto INPE")
                if normalizar_nome(r["estado"]) != "amazonas":
                    if 2003 <= ano <= 2024:
                        raise ValueError("Estado fora do arquivo AM")
                    continue
                dt = datetime.fromisoformat(r["data_pas"].strip())
                if (
                    dt.year != ano
                    or dt.tzinfo is not None
                    or normalizar_nome(r["pais"]) != "brasil"
                ):
                    raise ValueError("Data ou país incompatível")
                dia = dt.date().isoformat()
                sat = "NOAA-12" if dia < "2002-07-04" else "AQUA_M-T"
                if ano <= 2002 and r["satelite"].strip() != sat:
                    continue
                if ano >= 2003:
                    ident = r["foco_id"].strip()
                    if not ident or ident in unicos:
                        raise ValueError(f"ID de foco repetido ou ausente: {ano}")
                    unicos.add(ident)
                a, b = ("latitude", "longitude") if ano <= 2002 else ("lat", "lon")
                lat, lon = float(r[a]), float(r[b])
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError("Coordenadas inválidas")
                i = NOMES.get(normalizar_nome(r["municipio"]))
                row = meses[dt.month - 1]
                if row is None:
                    raise ValueError("Detecção fora da era histórica")
                if i is None:
                    raise ValueError(f"Município sem referência: {r['municipio']!r}")
                row[0] += 1
                row[i] += 1
                fontes[sat] += 1
    return meses, dict(fontes)


def xlsm_mapbiomas(path, territorio, mensal):
    # Os XLSM são lidos em modo somente dados. Não executamos macros,
    # vínculos externos ou fórmulas e não extraímos caminhos do ZIP.
    from openpyxl import load_workbook

    prefix = (MAP_MENSAL if mensal else MAP_ANUAL).removesuffix(
        "MULTIPLE_TERRITORIES.zip"
    )
    member = prefix + territorio + ".xlsm"
    with ZipFile(path) as z:
        info = z.getinfo(member)
        if info.file_size > 50 * 1024**2:
            raise ValueError("Planilha excede orçamento")
        raw = z.read(info)
    with ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist()) > 350 * 1024**2:
            raise ValueError("Planilha excede limite expandido")
    wb = load_workbook(
        io.BytesIO(raw), read_only=True, data_only=True, keep_links=False
    )
    try:
        ws = wb["MONTHLY_BURNED_AREAS" if mensal else "ANNUAL_FIRE_BY_COVERAGE"]
        if ws.max_row > 100000:
            raise ValueError("Planilha excede quantidade de registros")
        rows = ws.iter_rows(max_col=46, values_only=True)
        if next(rows) != (
            "CATEGORY_NAME",
            "TERRITORY_NAME",
            "GEOCODE",
            "CLASS_ID",
            "CLASS_NAME",
            *(f"y{y}" for y in ANO_MAP),
        ):
            raise ValueError("Cabeçalho MapBiomas incompatível")
        dados = defaultdict(dict)
        for _, nome, code, classe, label, *values in rows:
            k = str(code)
            if k != "13" if territorio == "STATES" else not k.startswith("13"):
                continue
            esperado = "Amazonas" if territorio == "STATES" else REF.get(k)
            if (
                esperado is None
                or not isinstance(nome, str)
                or normalizar_nome(nome.removesuffix(" - AM"))
                != normalizar_nome(esperado)
            ):
                raise ValueError(f"Nome/código incompatível no MapBiomas: {k}, {nome}")
            if classe in dados[k] or classe not in (
                range(1, 13) if mensal else CLASSES
            ):
                raise ValueError("Classe repetida ou inesperada")
            if mensal and label != MESES[classe - 1]:
                raise ValueError("Nome do mês incompatível")
            if any(
                type(v) not in (int, float) or not math.isfinite(v) or v < 0
                for v in values
            ):
                raise ValueError("Área inválida")
            dados[k][classe] = values
        if set(dados) != ({"13"} if territorio == "STATES" else set(REF)):
            raise ValueError("Municípios MapBiomas incompletos")
        if mensal and any(set(v) != set(range(1, 13)) for v in dados.values()):
            raise ValueError("Meses MapBiomas incompletos")
        return dados, {"membro": member, **ficha(raw)}
    finally:
        wb.close()


def gerar(raiz, portal, fontes):
    arquivos = fontes["arquivos"]
    for nome in arquivos:
        if identidade(raiz / nome) != {
            k: arquivos[nome][k] for k in ("bytes", "sha256")
        }:
            raise ValueError(f"Hash de origem alterado: {nome}")
    bruto = (portal / "catalogo.json").read_bytes()
    validar_fontes(fontes, bruto)
    cat = json.loads(bruto)
    geo = json.loads((portal / "mapa.json").read_bytes())
    inpe = {}
    estatisticas = {}
    for ano in ANO_INPE:
        inpe[str(ano)], estatisticas[str(ano)] = csv_inpe(raiz / f"{ano}.zip", ano)
    for ano in range(2026, horizonte(cat) + 1):
        inpe[str(ano)] = [None] * 12
    for r in cat["resultados"]:
        ano, mes = r["mes"].split("-")
        grupos = {g["codigo"]: g["deteccoes"] for g in r["municipios"]}
        row = [r["deteccoes"], *[grupos.get(c, 0) for c in CODIGOS]]
        row.append(row[0] - sum(row[1:]))
        if ano == "2025":
            if inpe[ano][int(mes) - 1] != row:
                raise ValueError("Arquivo anual de 2025 diverge da publicação mensal")
        elif int(ano) >= 2026:
            inpe[ano][int(mes) - 1] = row
    mapas = {}
    planilhas = {}
    for mensal, nome in ((False, "mapbiomas.zip"), (True, "mapbiomas_mensal.zip")):
        for terr in ("STATES", "MUNICIPALITIES"):
            mapas[mensal, terr], planilhas[f"{nome}/{terr}"] = xlsm_mapbiomas(
                raiz / nome, terr, mensal
            )

    def area(mensal, c, i, mes=None):
        d = mapas[mensal, "STATES" if c == "13" else "MUNICIPALITIES"][c]
        return round(
            100 * (d[mes][i] if mensal else math.fsum(v[i] for v in d.values()))
        )

    mapa = {}
    for i, ano in enumerate(ANO_MAP):
        mapa[str(ano)] = {
            "anual": [area(False, c, i) for c in ("13", *CODIGOS)],
            "mensal": [
                [area(True, c, i, m) for c in ("13", *CODIGOS)] for m in range(1, 13)
            ],
        }
    dados = {"versao": 1, "codigos": CODIGOS, "inpe": inpe, "mapbiomas": mapa}
    validar_dados(dados, cat)
    extras = {
        "planilhas": planilhas,
        "registros_por_satelite": estatisticas,
        "meses_catalogo": meses_catalogo(cat),
    }
    return artefatos(dados, {**fontes, **extras}, geo)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("originais", type=Path)
    p.add_argument("--portal", type=Path, default=Path("site"))
    p.add_argument("--baixar", action="store_true")
    p.add_argument(
        "--fixar",
        action="store_true",
        help="Fixar hashes em primeira aquisição revisada",
    )
    p.add_argument(
        "--fontes",
        type=Path,
        help="Manifesto de uma publicação histórica anterior, para importar em outro portal",
    )
    p.add_argument(
        "--atualizar-catalogo",
        action="store_true",
        help="Vincular novo catálogo sem perder meses anteriormente preservados",
    )
    p.add_argument(
        "--conferir",
        action="store_true",
        help="Somente conferir reprodução byte a byte",
    )
    args = p.parse_args()
    args.originais.mkdir(parents=True, exist_ok=True)
    portal = args.portal
    origens = portal / "historico/fontes.json"
    if args.fixar:
        if origens.exists() or args.conferir or args.fontes or args.atualizar_catalogo:
            p.error("Fixação apenas em publicação nova")
        arquivos = {}
        for nome, url in fontes_urls().items():
            f = (
                baixar(args.originais, nome, url)
                if args.baixar
                else args.originais / nome
            )
            arquivos[nome] = {"url": url, **identidade(f)}
        fontes = {
            "versao": 1,
            "referencia_ibge": MANIFESTO_SHA256,
            "catalogo_atual": ficha((portal / "catalogo.json").read_bytes()),
            "arquivos": arquivos,
            "acesso": "2026-12-30",
        }
    else:
        fontes = json.loads((args.fontes or origens).read_bytes())
        if args.atualizar_catalogo:
            if args.conferir:
                p.error("Não altere fontes em modo conferência")
            cat_bruto = (portal / "catalogo.json").read_bytes()
            novos = {r["mes"] for r in meses_catalogo(json.loads(cat_bruto))}
            antigos = {r["mes"] for r in fontes["meses_catalogo"]}
            if not antigos <= novos:
                raise ValueError(
                    "Novo catálogo perderia meses históricos; consolide a fonte anual primeiro"
                )
            fontes["catalogo_atual"] = ficha(cat_bruto)
        if args.baixar:
            for nome, url in fontes_urls().items():
                baixar(args.originais, nome, url)
    a = gerar(args.originais, portal, fontes)
    destino = portal / "historico"
    if args.conferir:
        for nome, b in a.items():
            if (destino / nome).read_bytes() != b:
                raise ValueError(f"Reprodução divergente: {nome}")
        print("Histórico reproduzido byte a byte")
        return
    destino.mkdir(exist_ok=True)
    for nome, b in a.items():
        (destino / nome).write_bytes(b)
    cat = json.loads((portal / "catalogo.json").read_bytes())
    geo = json.loads((portal / "mapa.json").read_bytes())
    (portal / "index.html").write_bytes(incluir_link(_index(cat, geo)))
    (portal / "_headers").write_text(incluir_csp(_headers()), encoding="utf-8")
    print(json_bytes({"arquivos": len(a), "bytes": sum(map(len, a.values()))}).decode())


if __name__ == "__main__":
    main()
