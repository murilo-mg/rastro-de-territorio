"""Portal estático mensal, gerado exclusivamente de resultados verificados."""

import fcntl
import html
import json
import os
import shutil
import tempfile
from pathlib import Path
from string import Template

from .caderno import CSS, FIXTURE_SHA256, _hash_csp, _renderizar
from .coleta import ler_aquisicao
from .exportacao import _artefatos, _csv_bytes, _json_bytes
from .limites import LIMITE_HTML
from .resultado import verificar_resultado
from .territorio import carregar_referencia

LIMITE_PORTAL = 128 * 1024 * 1024
LIMITE_MESES = 120

PORTAL_CSS = CSS + """
@media(max-width:700px){
#resultados tr[hidden]{display:none!important}
#resultados tr{display:block;border:1px solid var(--linha);margin:0 0 14px}
#resultados tr>*{display:flex;gap:12px;align-items:flex-start;text-align:left;white-space:normal}
#resultados tr>*::before{content:attr(data-label);flex:0 0 34%;font-weight:650}
#resultados td:last-child{display:block}
#resultados td:last-child::before{display:block;margin-bottom:6px}
#resultados a{display:inline-block;margin:0 8px 6px 0}
.tabela:has(#resultados){overflow:visible}
.tabela:has(#resultados) table{display:block}
.tabela:has(#resultados) caption{display:block;width:100%;text-align:left}
.tabela:has(#resultados) thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.tabela:has(#resultados) tbody{display:block}
}
""".strip()

JS = r'''
"use strict";
const catalogo=JSON.parse(document.getElementById("dados").textContent);
const meses=document.getElementById("mes"), municipio=document.getElementById("municipio");
const linhas=[...document.querySelectorAll("#resultados tr")];
const formato=new Intl.NumberFormat("pt-BR");
const consulta=new URLSearchParams(window.location.search);
for (const [seletor,chave] of [[meses,"mes"],[municipio,"municipio"]]) {
  const valor=consulta.get(chave);
  if (valor && [...seletor.options].some(opcao=>opcao.value===valor)) seletor.value=valor;
}
function atualizar(compartilhar=false) {
  let exibidos=0;
  linhas.forEach((tr,i)=>{
    const r=catalogo.resultados[i];
    tr.hidden=Boolean(meses.value && meses.value!==r.mes);
    if(!tr.hidden) exibidos++;
    const g=r.municipios.find(g=>(g.codigo || "@sem_codigo")===municipio.value);
    const n=municipio.value ? (g?.deteccoes || 0) : r.deteccoes;
    tr.querySelector(".contagem").textContent=formato.format(n);
    tr.querySelector(".situacao").textContent=municipio.value && !g ? "Sem registro neste recorte; cobertura desconhecida" : "Cobertura desconhecida";
  });
  document.getElementById("estado").textContent=exibidos+" mês(es) exibido(s) · "+municipio.selectedOptions[0].textContent+". Os downloads e cadernos contêm o mês inteiro.";
  if (compartilhar) {
    const url=new URL(window.location.href);
    for (const [chave,valor] of [["mes",meses.value],["municipio",municipio.value]]) {
      if (valor) url.searchParams.set(chave,valor);
      else url.searchParams.delete(chave);
    }
    window.history.replaceState(null,"",url);
  }
}
meses.disabled=false;municipio.disabled=false;
meses.addEventListener("change",()=>atualizar(true));municipio.addEventListener("change",()=>atualizar(true));
atualizar();
'''.strip()


def _cabecalhos_cloudflare():
    csp = (f"default-src 'none'; script-src 'sha256-{_hash_csp(JS)}'; "
           f"style-src 'sha256-{_hash_csp(PORTAL_CSS)}'; connect-src 'none'; "
           "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return ("/*\n"
            "  X-Content-Type-Options: nosniff\n"
            "  Referrer-Policy: no-referrer\n"
            "  X-Frame-Options: DENY\n"
            "  Permissions-Policy: camera=(), microphone=(), geolocation=(), usb=()\n"
            "  Cache-Control: public, max-age=300\n"
            f"  Content-Security-Policy: {csp}\n")

PAGINA = Template('''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="$csp"><title>Rastro de Território · consulta mensal</title><style>$css</style></head>
<body><a class="pular" href="#conteudo">Pular para o conteúdo</a>
<div class="marca"><strong>RASTRO DE TERRITÓRIO</strong><span>Amazonas · AQUA_M-T · UTC</span></div>
<main id="conteudo"><header><span class="etiqueta">Observações ambientais com procedência</span>
<h1>O Amazonas, mês a mês</h1><p class="subtitulo">Consulte detecções registradas, explore cada mês e confira de onde vieram os números.</p></header>
<p class="aviso"><strong>Detecções não são incêndios distintos nem área queimada.</strong> Zero indica ausência de registros neste recorte. A cobertura observacional não é informada pelo CSV. Meses ausentes não são preenchidos com zero.</p>
<section aria-labelledby="consulta"><h2 id="consulta">Consultar os resultados</h2>
<p>$n_meses mês(es) disponível(is). O registro de coleta é associado por hash quando fornecido; ele não autentica a resposta do servidor. Resultados da fixture conhecida estão identificados como sintéticos.</p>
<div class="filtros"><label for="mes">Período<select id="mes" disabled><option value="">Todos os meses disponíveis</option>$meses</select></label>
<label for="municipio">Município ou grupo<select id="municipio" disabled><option value="">Amazonas · todos os grupos</option>$municipios</select></label></div>
<noscript><p>Os filtros precisam de JavaScript. Todos os meses, cadernos e downloads continuam disponíveis abaixo.</p></noscript>
<p id="estado" class="nota" role="status" aria-live="polite">Todos os meses disponíveis · Amazonas</p>
<div class="tabela"><table><caption>Contagens mensais absolutas; diferenças podem refletir sazonalidade e condições de observação. Os links abrem resultados completos.</caption>
<thead><tr><th scope="col">Mês UTC</th><th scope="col">Entrada</th><th scope="col" class="num">Detecções</th><th scope="col">Cobertura</th><th scope="col">Explorar e baixar</th></tr></thead>
<tbody id="resultados">$linhas</tbody></table></div>
<p><a href="resumo_mensal.csv" download>Baixar resumo de todos os meses (CSV)</a> · <a href="catalogo.json" download>Baixar catálogo e hashes (JSON)</a></p></section>
<section><h2>Como ler esta consulta</h2><ul>
<li>Os filtros de mês e município ficam na URL para compartilhar a consulta. O filtro municipal altera a contagem da tabela; cadernos e arquivos para download preservam o resultado completo de cada mês.</li>
<li>O catálogo aceita uma execução por mês para evitar contar revisões da mesma entrada duas vezes. A referência cadastral é a DTB 2025 do IBGE; ela não valida a localização dos pontos.</li>
<li>O grupo sem código reúne observações que não podem ser atribuídas a um município válido pelo campo informado.</li>
<li>As séries diárias nos cadernos são descritivas. Comparações requerem avaliação da cobertura, sazonalidade e consistência do sensor.</li></ul>
<p>Referência metodológica: <a href="https://data.inpe.br/queimadas/faq/" rel="noreferrer">INPE / Programa Queimadas, FAQ</a>. Os dados do Programa e as tabelas derivadas neste portal são disponibilizados sob CC BY-SA 4.0 (questão 46). Filtragem e agregação são transformações deste projeto, sem endosso do INPE. O catálogo registra o snapshot, o momento da exportação e, quando fornecido, o acesso registrado na coleta.</p></section>
</main><footer>Portal 2 · funciona offline · sem rastreamento · nenhuma consulta externa automática</footer>
<script type="application/json" id="dados">$dados</script><script>$js</script></body></html>''')


def _pagina(catalogo):
    resultados = catalogo["resultados"]
    opcoes = "".join(f'<option value="{r["mes"]}">{r["mes"]}</option>' for r in resultados)
    municipios = dict(carregar_referencia().municipios)
    for r in resultados:
        for g in r["municipios"]:
            if g["codigo"] and g["codigo"] not in municipios:
                municipios[g["codigo"]] = "Código não encontrado na DTB 2025"
    selecao = "".join(f'<option value="{c}">{html.escape(c + " · " + n)}</option>'
                      for c, n in sorted(municipios.items(), key=lambda x: (x[1], x[0])))
    selecao += '<option value="@sem_codigo">Sem código (grupo não territorial)</option>'
    linhas = []
    for r in resultados:
        h = r["execucao_sha256"]
        base = f"resultados/{h}"
        links = [f'<a href="cadernos/{h}.html">Abrir caderno de {r["mes"]}</a>',
                 f'<a download href="{base}/por_municipio.csv">CSV municipal</a>',
                 f'<a download href="{base}/por_dia.csv">CSV diário</a>',
                 f'<a download href="{base}/manifesto.json">Manifesto</a>']
        if r["matriz_disponivel"]:
            links.append(f'<a download href="{base}/por_municipio_dia.csv">CSV município × dia</a>')
        aquisicao = r["aquisicao"]
        if r["sintetico"]:
            entrada = "Sintética · teste"
        elif aquisicao:
            entrada = "Coleta INPE registrada · acesso " + aquisicao["acesso_em_utc"][:10]
        else:
            entrada = "Local · origem a conferir"
        linhas.append(f'<tr><th scope="row" data-label="Mês UTC">{r["mes"]}</th>'
                      f'<td data-label="Entrada">{entrada}</td>'
                      f'<td data-label="Detecções" class="num contagem">{r["deteccoes"]}</td>'
                      f'<td data-label="Cobertura" class="situacao">Cobertura desconhecida</td>'
                      f'<td data-label="Explorar e baixar">{" · ".join(links)}</td></tr>')
    dados = json.dumps(catalogo, ensure_ascii=True, sort_keys=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    csp = f"default-src 'none'; script-src 'sha256-{_hash_csp(JS)}'; style-src 'sha256-{_hash_csp(PORTAL_CSS)}'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
    return PAGINA.substitute(css=PORTAL_CSS, js=JS, csp=html.escape(csp, quote=True), dados=dados,
                             n_meses=len(resultados), meses=opcoes, municipios=selecao,
                             linhas="".join(linhas)).encode("utf-8")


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
                })
            if usados != set(registros):
                raise ValueError("Registro de aquisição sem resultado correspondente")
            resultados.sort(key=lambda r: r["mes"])
            catalogo = {"versao_portal": 2, "resultados": resultados}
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
