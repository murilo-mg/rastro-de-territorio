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

PORTAL_CSS = CSS + """
.portal-shell{max-width:1320px}
.portal-bar{background:#172f2b;color:#eff4ed;padding:0 max(24px,calc((100vw - 1320px)/2));display:flex;align-items:center;justify-content:space-between;min-height:58px;font:12px ui-monospace,monospace;letter-spacing:.08em}
.portal-bar strong{font-size:13px;letter-spacing:.12em}.portal-bar span{color:#b8c9c0}
.portal-intro{padding:54px 0 32px;display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:40px;align-items:end}
.portal-intro h1{max-width:780px;font-size:clamp(38px,6vw,68px);letter-spacing:-.055em;margin:12px 0 15px}.ponto{color:#9b6b31}
.portal-intro .subtitulo{font-size:18px;max-width:680px}
.carimbo{border-left:1px solid var(--linha);padding:6px 0 6px 18px;font:12px/1.7 ui-monospace,monospace;color:var(--muted)}
.carimbo strong{display:block;color:var(--tinta);font-size:13px;font-weight:650}
.barra-filtros{background:#e8ede5;border-block:1px solid var(--linha);padding:14px max(24px,calc((100vw - 1320px)/2));display:flex;gap:14px;align-items:end;flex-wrap:wrap}
.barra-filtros label{font-size:11px;text-transform:uppercase;letter-spacing:.06em;display:flex;flex-direction:column;gap:5px}
.barra-filtros select{min-width:190px;background:#fffefa}.barra-filtros label:nth-child(2) select{min-width:260px}
.barra-filtros .nota{margin-left:auto;font:12px ui-monospace,monospace}
.portal-shell section{border:0;border-top:1px solid var(--linha);background:transparent;padding:28px 0;margin:0}
.portal-shell section h2{font-size:20px;letter-spacing:-.02em}
.section-kicker{font:11px ui-monospace,monospace;text-transform:uppercase;letter-spacing:.1em;color:var(--rio);margin-bottom:7px}
.metricas{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-block:1px solid var(--linha);margin:8px 0 28px;background:#fffefa}
.metrica{padding:19px 22px;border-right:1px solid var(--linha)}.metrica:last-child{border:0}
.metrica small{display:block;color:var(--muted);font:11px ui-monospace,monospace;text-transform:uppercase;letter-spacing:.07em}
.metrica strong{display:block;font-size:31px;line-height:1.25;font-variant-numeric:tabular-nums;letter-spacing:-.04em;margin:5px 0}
.metrica span{font-size:12px;color:var(--muted)}
.analise-grid{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(300px,.8fr);gap:34px;align-items:start}
.painel{background:#fffefa;border:1px solid var(--linha);padding:20px 22px;min-width:0}
.painel-topo{display:flex;justify-content:space-between;gap:16px;align-items:start;margin-bottom:14px}
.painel-topo h2{margin:0}.painel-topo p{font-size:12px;color:var(--muted);margin:5px 0}
.chip{font:11px ui-monospace,monospace;border:1px solid var(--linha);padding:4px 7px;white-space:nowrap;color:var(--muted)}
.grafico-portal{width:100%;height:auto;display:block;overflow:visible}.grafico-portal text{font:11px ui-monospace,monospace;fill:var(--muted)}
.grafico-portal .serie-area{fill:#1b635315}.grafico-portal .serie-linha{fill:none;stroke:#1b6353;stroke-width:2.5;vector-effect:non-scaling-stroke}
.grafico-portal .serie-ponto{fill:#fffefa;stroke:#1b6353;stroke-width:2;vector-effect:non-scaling-stroke}
.legenda-grafico{font-size:11px;color:var(--muted);display:flex;justify-content:space-between;margin-top:8px}
.ranking-controls{display:flex;gap:8px;margin:12px 0}.ranking-controls input{min-width:0;padding:8px 10px;font-size:13px}.ranking-controls select{padding:8px;font-size:12px}
.ranking-lista{list-style:none;padding:0;margin:0;max-height:390px;overflow:auto}.ranking-lista li{display:grid;grid-template-columns:27px minmax(0,1fr) auto;gap:9px;align-items:center;border-top:1px solid #e5e9e2;padding:9px 0;font-size:12px}
.ranking-lista li button{border:0;padding:0;background:none;text-align:left;font-size:12px;overflow-wrap:anywhere}.ranking-lista li button:hover{text-decoration:underline}
.ranking-pos{color:#78857d;font:11px ui-monospace,monospace}.ranking-valor{font:12px ui-monospace,monospace;font-variant-numeric:tabular-nums}
.barra-rank{height:3px;background:#e4eae2;grid-column:2/4;margin-top:-7px;width:100%;display:block}.barra-rank rect{fill:#1b6353}
.tabela-dados table{font-variant-numeric:tabular-nums}.tabela-dados th{font:11px ui-monospace,monospace;text-transform:uppercase;letter-spacing:.04em}
.tabela-dados td{font-size:12px}.tabela-dados td.hash{font:11px ui-monospace,monospace;overflow-wrap:anywhere}
.portal-aviso{border-left:3px solid #a87931;background:#ece8db;padding:13px 16px;font-size:13px;color:#374b43;margin:0 0 20px}
.rastro-details{background:#fffefa;border:1px solid var(--linha);padding:0 17px;margin:10px 0}.rastro-details summary{font-size:13px}.rastro-details dl{grid-template-columns:170px minmax(0,1fr);font-size:12px}
.links-dados{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:12px;margin-top:16px}
.sem-dados{font-size:13px;color:var(--muted);padding:30px 0;text-align:center}
@media(max-width:800px){.portal-intro{grid-template-columns:1fr;gap:18px;padding-top:34px}.carimbo{border-left:0;border-top:1px solid var(--linha);padding:12px 0 0}.analise-grid{grid-template-columns:1fr}.barra-filtros .nota{width:100%;margin:2px 0 0}}
@media(max-width:560px){.portal-bar{padding-inline:14px}.portal-bar span{font-size:10px}.barra-filtros{padding-inline:14px}.barra-filtros label,.barra-filtros label:nth-child(2){flex:1;min-width:130px}.barra-filtros select,.barra-filtros label:nth-child(2) select{min-width:0;width:100%}.metricas{grid-template-columns:1fr 1fr}.metrica{padding:14px;border-bottom:1px solid var(--linha)}.metrica:nth-child(2){border-right:0}.metrica:nth-child(n+3){border-bottom:0}.metrica strong{font-size:25px}.portal-shell{width:calc(100% - 28px)}.painel{padding:15px}.rastro-details dl{grid-template-columns:1fr;gap:3px}}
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
const nomeMunicipio=c=>[...municipio.options].find(o=>o.value===(c||"@sem_codigo"))?.textContent || (c||"Sem código");
const NS="http://www.w3.org/2000/svg";
function elemento(nome,atributos={}){const e=document.createElementNS(NS,nome);for(const [k,v] of Object.entries(atributos))e.setAttribute(k,v);return e}
function renderizarSerie(r,codigo){
  const svg=document.getElementById("serie-diaria");svg.replaceChildren();
  const matriz=(r.municipios_diarios||[]).find(x=>(x.codigo||"@sem_codigo")===codigo);
  const serie=codigo?(matriz?.valores||r.dias.map(()=>0)):r.dias.map(d=>d[1]);
  const max=Math.max(1,...serie),W=760,H=230,L=43,R=12,T=12,B=31,iw=W-L-R,ih=H-T-B;
  svg.setAttribute("viewBox",`0 0 ${W} ${H}`);svg.setAttribute("role","img");
  svg.setAttribute("aria-label",`Série diária de ${nomeMunicipio(codigo)} em ${r.mes}; escala de zero a ${formato.format(max)} detecções`);
  for(let i=0;i<4;i++){const y=T+ih*i/3,v=Math.round(max*(1-i/3));svg.append(elemento("line",{x1:L,y1:y,x2:W-R,y2:y,stroke:"#d3dbd2","stroke-width":"1"}));const t=elemento("text",{x:L-8,y:y+4,"text-anchor":"end"});t.textContent=formato.format(v);svg.append(t)}
  const points=serie.map((v,i)=>[L+(serie.length<2?0:iw*i/(serie.length-1)),T+ih*(1-v/max)]);
  const d=points.map(([x,y],i)=>`${i?"L":"M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const area=`${d} L${points.at(-1)[0]},${T+ih} L${points[0][0]},${T+ih} Z`;
  svg.append(elemento("path",{d:area,class:"serie-area"}),elemento("path",{d,class:"serie-linha"}));
  for(const i of [0,Math.floor((serie.length-1)/2),serie.length-1]){const [x,y]=points[i],t=elemento("text",{x,y:H-7,"text-anchor":i===0?"start":i===serie.length-1?"end":"middle"});t.textContent=r.dias[i][0].slice(8);svg.append(t)}
  document.getElementById("legenda-serie").textContent=`${codigo?nomeMunicipio(codigo):"Amazonas"} · ${r.mes} · UTC`;
  document.getElementById("soma-serie").textContent=`${formato.format(serie.reduce((a,b)=>a+b,0))} no período`;
}
function renderizarRanking(r,codigo){
  const lista=document.getElementById("ranking");lista.replaceChildren();
  const busca=document.getElementById("busca-municipio").value.trim().toLocaleLowerCase("pt-BR");
  const ordenar=document.getElementById("ordenar-ranking").value;
  let grupos=r.municipios.map(g=>({codigo:g.codigo,n:g.deteccoes,nome:nomeMunicipio(g.codigo)}));
  if(codigo)grupos=grupos.filter(g=>g.codigo===(codigo==="@sem_codigo"?null:codigo));
  grupos=grupos.filter(g=>`${g.nome} ${g.codigo||""}`.toLocaleLowerCase("pt-BR").includes(busca));
  grupos.sort(ordenar==="nome"?(a,b)=>a.nome.localeCompare(b.nome,"pt-BR"):(a,b)=>b.n-a.n||a.nome.localeCompare(b.nome,"pt-BR"));
  if(!grupos.length){const li=document.createElement("li");li.className="sem-dados";li.textContent="Nenhum grupo corresponde a esta busca.";lista.append(li);return}
  const maior=Math.max(1,...grupos.map(g=>g.n));
  grupos.forEach((g,i)=>{const li=document.createElement("li"),pos=document.createElement("span"),btn=document.createElement("button"),valor=document.createElement("span"),faixa=elemento("svg",{viewBox:"0 0 100 3",preserveAspectRatio:"none",class:"barra-rank","aria-hidden":"true"}),barra=elemento("rect",{x:"0",y:"0",width:String(Math.max(1,g.n/maior*100)),height:"3"});
    pos.className="ranking-pos";pos.textContent=String(i+1).padStart(2,"0");btn.type="button";btn.textContent=g.nome;btn.title="Filtrar por este município";btn.addEventListener("click",()=>{municipio.value=g.codigo||"@sem_codigo";atualizar(true)});
    valor.className="ranking-valor";valor.textContent=formato.format(g.n);faixa.append(barra);li.append(pos,btn,valor,faixa);lista.append(li);
  });
  document.getElementById("ranking-count").textContent=`${grupos.length} grupo(s) · ${r.mes}`;
}
function renderizarMetadados(r,conjunto,codigo){
  const grupos=new Set(conjunto.flatMap(x=>x.municipios.filter(g=>!codigo||((g.codigo||"@sem_codigo")===codigo)).map(g=>g.codigo||"@sem_codigo")));
  const total=conjunto.reduce((s,x)=>s+(codigo?(x.municipios.find(g=>(g.codigo||"@sem_codigo")===codigo)?.deteccoes||0):x.deteccoes),0);
  document.getElementById("met-total").textContent=formato.format(total);
  document.getElementById("met-municipios").textContent=formato.format(grupos.size);
  document.getElementById("met-dias").textContent=formato.format(conjunto.reduce((s,x)=>s+x.dias.filter(d=>d[1]>0).length,0));
  document.getElementById("met-periodo").textContent=conjunto.length===1?r.mes:`${conjunto[0].mes} — ${conjunto.at(-1).mes}`;
  document.getElementById("carimbo-periodo").textContent=`${catalogo.resultados.length} mês(es) no catálogo`;
  document.getElementById("origem").textContent=r.sintetico?"Fixture sintética":r.aquisicao?"Coleta registrada":"Entrada local · origem a conferir";
  document.getElementById("hash-snapshot").textContent=r.snapshot_sha256;
  document.getElementById("hash-execucao").textContent=r.execucao_sha256;
  document.getElementById("id-recorte").textContent=`${r.recorte.satelite} · estado ${r.recorte.estado_id} · ${r.recorte.fuso_agregacao}`;
  document.getElementById("link-manifesto").href=`resultados/${r.execucao_sha256}/manifesto.json`;
  document.getElementById("link-contexto").href=`resultados/${r.execucao_sha256}/contexto.json`;
}
function atualizar(compartilhar=false) {
  const codigo=municipio.value,selecionado=meses.value;
  let exibidos=0;
  linhas.forEach((tr,i)=>{
    const r=catalogo.resultados[i];
    tr.hidden=Boolean(selecionado && selecionado!==r.mes);
    if(!tr.hidden) exibidos++;
    const g=r.municipios.find(g=>(g.codigo || "@sem_codigo")===codigo);
    const n=codigo ? (g?.deteccoes || 0) : r.deteccoes;
    tr.querySelector(".contagem").textContent=formato.format(n);
    tr.querySelector(".situacao").textContent=codigo && !g ? "Sem registro neste recorte; cobertura desconhecida" : "Cobertura desconhecida";
  });
  const conjunto=catalogo.resultados.filter(r=>!selecionado||r.mes===selecionado),serie=conjunto.length?conjunto.at(-1):catalogo.resultados.at(-1);
  const total=codigo?conjunto.reduce((s,r)=>s+(r.municipios.find(g=>(g.codigo||"@sem_codigo")===codigo)?.deteccoes||0),0):conjunto.reduce((s,r)=>s+r.deteccoes,0);
  document.getElementById("estado").textContent=exibidos+" mês(es) no recorte · "+municipio.selectedOptions[0].textContent+" · "+formato.format(total)+" detecções";
  if(serie){renderizarMetadados(serie,conjunto,codigo);renderizarSerie(serie,codigo);renderizarRanking(serie,codigo);}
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
document.getElementById("busca-municipio").addEventListener("input",()=>atualizar());
document.getElementById("ordenar-ranking").addEventListener("change",()=>atualizar());
atualizar();
'''.strip()


def _cabecalhos_cloudflare(*, legado=False):
    script_caderno = "" if legado else f" 'sha256-{_hash_csp(CADERNO_JS)}'"
    estilo_caderno = "" if legado else f" 'sha256-{_hash_csp(CSS)}'"
    csp = (f"default-src 'none'; script-src 'sha256-{_hash_csp(JS)}'{script_caderno}; "
           f"style-src 'sha256-{_hash_csp(PORTAL_CSS)}'{estilo_caderno}; connect-src 'none'; "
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
<meta http-equiv="Content-Security-Policy" content="$csp"><title>Rastro de Território · painel de análise</title><style>$css</style></head>
<body><a class="pular" href="#conteudo">Pular para o conteúdo</a><div class="portal-bar"><strong>RT / OBSERVATÓRIO</strong><span>AMAZONAS · AQUA_M-T · UTC</span></div>
<main id="conteudo" class="portal-shell"><header class="portal-intro"><div><span class="etiqueta">Série de observações · Amazonas</span>
<h1>Rastro de<br>Território<span class="ponto">.</span></h1><p class="subtitulo">Explore a distribuição temporal e municipal das detecções, compare recortes e rastreie cada número até os arquivos de origem.</p></div>
<div class="carimbo"><strong>PAINEL DE ANÁLISE</strong>produto técnico · dados versionados<br>recortes mensais · agregação em UTC<br><span id="carimbo-periodo">catálogo local</span></div></header>
<div class="barra-filtros"><label for="mes">Mês<select id="mes" disabled><option value="">Todos os meses</option>$meses</select></label>
<label for="municipio">Município<select id="municipio" disabled><option value="">Amazonas · todos os grupos</option>$municipios</select></label><p id="estado" class="nota" role="status" aria-live="polite">Preparando consulta…</p></div>
<noscript><p class="portal-aviso">A interação requer JavaScript. A tabela, os CSVs, manifestos e cadernos permanecem acessíveis abaixo.</p></noscript>
<section aria-labelledby="visao-geral"><div class="section-kicker">01 / resumo do recorte</div><h2 id="visao-geral">Leitura rápida</h2><div class="metricas">
<div class="metrica"><small>Detecções no recorte</small><strong id="met-total">—</strong><span>contagem do arquivo · não é área queimada</span></div>
<div class="metrica"><small>Grupos com registro</small><strong id="met-municipios">—</strong><span>códigos e grupo sem código</span></div>
<div class="metrica"><small>Dias com observação</small><strong id="met-dias">—</strong><span>dias com pelo menos um registro</span></div>
<div class="metrica"><small>Período analisado</small><strong id="met-periodo">—</strong><span>mês civil · referência UTC</span></div></div>
<p class="portal-aviso"><strong>Limite de interpretação.</strong> Detecções não representam incêndios distintos nem área queimada. Cobertura observacional não informada na entrada; ausência de registro não prova ausência de ocorrência. Meses ausentes não são preenchidos com zero.</p></section>
<section aria-labelledby="investigacao"><div class="section-kicker">02 / exploração</div><h2 id="investigacao">Quando e onde os registros aparecem</h2><div class="analise-grid">
<article class="painel"><div class="painel-topo"><div><h2>Série diária</h2><p>Contagem por dia civil UTC no mês selecionado ou no último mês disponível.</p></div><span class="chip" id="soma-serie">—</span></div>
<svg id="serie-diaria" class="grafico-portal" viewBox="0 0 760 230" aria-label="Série diária" role="img"></svg><div class="legenda-grafico"><span id="legenda-serie">—</span><span>Fonte: agregação verificada</span></div></article>
<article class="painel"><div class="painel-topo"><div><h2>Municípios</h2><p>Ordene e selecione um grupo para filtrar os meses.</p></div><span class="chip" id="ranking-count">ranking</span></div>
<div class="ranking-controls"><label class="pular" for="busca-municipio">Buscar município</label><input id="busca-municipio" type="search" placeholder="Buscar nome ou código" aria-label="Buscar município"><select id="ordenar-ranking" aria-label="Ordenar municípios"><option value="total">Maior contagem</option><option value="nome">Nome A–Z</option></select></div><ol id="ranking" class="ranking-lista"></ol></article></div></section>
<section aria-labelledby="resultados-titulo"><div class="section-kicker">03 / arquivos reproduzíveis</div><h2 id="resultados-titulo">Resultados e downloads</h2><p class="nota">A seleção municipal altera as contagens desta tabela. CSVs e cadernos preservam cada execução mensal completa.</p>
<div class="tabela tabela-dados"><table><caption>Uma execução por mês · valores absolutos · cobertura desconhecida.</caption><thead><tr><th scope="col">Mês UTC</th><th scope="col">Entrada</th><th scope="col" class="num">Detecções</th><th scope="col">Cobertura</th><th scope="col">Artefatos</th></tr></thead><tbody id="resultados">$linhas</tbody></table></div>
<div class="links-dados"><a href="resumo_mensal.csv" download>Resumo mensal · CSV</a><a href="catalogo.json" download>Catálogo completo · JSON</a></div></section>
<section aria-labelledby="procedencia"><div class="section-kicker">04 / auditoria</div><h2 id="procedencia">Procedência e método</h2><p class="nota">Hashes permitem conferir integridade dos arquivos; não autenticam o servidor de origem nem a validade científica do conteúdo.</p>
<details class="rastro-details"><summary>Ver identificadores, recorte e arquivos</summary><dl><dt>Entrada registrada</dt><dd id="origem">—</dd><dt>Recorte</dt><dd id="id-recorte">—</dd><dt>SHA-256 do snapshot</dt><dd class="hash" id="hash-snapshot">—</dd><dt>SHA-256 da execução</dt><dd class="hash" id="hash-execucao">—</dd><dt>Arquivos</dt><dd><a id="link-manifesto" href="#">Manifesto</a> · <a id="link-contexto" href="#">Contexto da exportação</a></dd></dl></details>
<p>Referência municipal: DTB 2025 do IBGE para códigos e nomes, sem validação espacial dos pontos. Metodologia: <a href="https://data.inpe.br/queimadas/faq/" rel="noreferrer">FAQ do Programa Queimadas / INPE</a>. Dados e tabelas derivadas seguem a atribuição e CC BY-SA 4.0 informadas pelo INPE; as transformações são deste projeto, sem endosso institucional.</p></section>
</main><footer>Rastro de Território · versão estática · sem rastreamento · sem consultas automáticas à rede · catálogo com $n_meses período(s)</footer>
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
