"""HTML cartográfico autossuficiente, sem CDN, WebGL ou chamadas de rede."""

import html
import json
from string import Template

from ..caderno import _hash_csp

MAP_CSS = """
:root{color-scheme:light;--ink:#18332e;--muted:#536b61;--line:#d8e0d7;--paper:#f5f6ef;--card:#fffefa;--accent:#23695b}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.55 system-ui,sans-serif}
a{color:#165e50;text-underline-offset:3px}a:focus-visible,button:focus-visible,select:focus-visible{outline:3px solid #b56c17;outline-offset:3px}
.skip{position:absolute;left:-9999px}.skip:focus{left:12px;top:8px;background:white;padding:10px;z-index:9}
header{background:#17352f;color:#fff;padding:18px max(20px,calc((100vw - 1240px)/2));display:flex;align-items:center;justify-content:space-between;gap:18px;flex-wrap:wrap}header a{color:#dceee6}
header strong{font-size:14px;letter-spacing:.1em}
main,footer{max-width:1240px;margin:auto;padding:0 22px}footer{padding-block:24px;color:var(--muted);font-size:13px}
h1{font-size:clamp(34px,4.5vw,55px);line-height:1.08;letter-spacing:-.045em;margin:32px 0 10px}h2{font-size:21px;letter-spacing:-.02em;margin:0 0 8px}h3{font-size:17px;margin:15px 0 6px}
.intro{color:var(--muted);max-width:850px;margin:0 0 25px}.filters{display:flex;gap:12px;align-items:end;flex-wrap:wrap;padding:16px;background:#e6ede6;border:1px solid var(--line);border-radius:8px}
label{display:flex;flex-direction:column;gap:6px;font-weight:650;font-size:13px;flex:1;min-width:160px}select,button{font:inherit;color:var(--ink);background:var(--card);border:1px solid #879c90;border-radius:5px;padding:9px;min-height:42px;max-width:100%}
button{cursor:pointer}button:disabled,select:disabled{opacity:.65;cursor:default}.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1px;background:var(--line);border:1px solid var(--line);margin:16px 0;border-radius:8px;overflow:hidden}.metric{background:var(--card);padding:15px}
.metric span{display:block;color:var(--muted);font-size:12px}.metric strong{font-size:clamp(20px,3vw,29px);font-variant-numeric:tabular-nums}
.layout{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(290px,1fr);gap:16px;align-items:start}
.panel{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:18px;min-width:0}
.map-head{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center}.zoom{display:flex;gap:5px}.zoom button{min-width:42px}
#mapa{width:100%;height:auto;background:#edf1e9;border:1px solid var(--line);border-radius:6px;display:block;aspect-ratio:1.45}
.mun{fill:#e0e7df;stroke:#789389;stroke-width:.8;stroke-linejoin:round;cursor:pointer}.mun.selected{fill:#c2d6c8;stroke:#1b6253;stroke-width:2.2}.symbol{fill:#b65b28;fill-opacity:.68;stroke:#733717;stroke-width:.7;pointer-events:none}.hex{stroke:#70381f;stroke-width:.15;cursor:pointer}.hex.selected{stroke:#17352f;stroke-width:1.2}
.legend{display:flex;gap:12px;flex-wrap:wrap;align-items:center;font-size:12px;color:var(--muted);margin:8px 0}.legend svg{width:180px;height:37px;vertical-align:middle}.swatch{display:inline-block;width:13px;height:13px;border:1px solid #8d7158;margin-right:4px;vertical-align:middle}.c1{background:#f7d19a}.c2{background:#eea34a}.c3{background:#d36a24}.c4{background:#8c371c}
.note{font-size:13px;color:var(--muted);margin:8px 0}.alert{background:#f8eddc;border-left:3px solid #b67a35;padding:10px 13px;font-size:13px;margin:14px 0}
.status{font-size:13px;color:var(--muted);min-height:1.5em}.detail{background:#eaf1e8;padding:12px;border-radius:6px;margin:12px 0;min-height:54px}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}th,td{text-align:left;border-bottom:1px solid var(--line);padding:8px 6px}th{color:var(--muted);font-size:12px}td.num,th.num{text-align:right}caption{font-size:12px;text-align:left;color:var(--muted);padding:4px 0}
.table-scroll{overflow:auto;max-height:440px}tbody tr:hover{background:#f0f3e9}tr.current{background:#dce9de}td button{padding:3px 0;border:0;min-height:0;background:transparent;text-decoration:underline;text-align:left}
section{margin:22px 0}.links{display:flex;flex-wrap:wrap;gap:16px}code{overflow-wrap:anywhere;font-size:12px}dl{display:grid;grid-template-columns:150px 1fr;gap:8px;margin:12px 0}dt{color:var(--muted);font-size:12px}dd{margin:0;min-width:0;overflow-wrap:anywhere}
[hidden]{display:none!important}@media(max-width:820px){.layout{grid-template-columns:1fr}.cards{grid-template-columns:repeat(2,1fr)}main,footer{padding-inline:13px}.panel{padding:12px}.filters label{min-width:130px}dl{grid-template-columns:1fr;gap:2px}}
""".strip()

MAP_JS = r"""
"use strict";
const DATA=JSON.parse(document.getElementById("dados-mapa").textContent);
const $=id=>document.getElementById(id), fmt=new Intl.NumberFormat("pt-BR"), NS="http://www.w3.org/2000/svg";
const mes=$("mes"), modo=$("modo"), mun=$("municipio"), celula=$("celula");
const nomes=Object.fromEntries(Object.entries(DATA.municipios).map(([c,v])=>[c,v.nome]));
const max=Math.max(1,...DATA.periodos.flatMap(p=>[...Object.values(p.inpe),...Object.values(p.diagnostico?.espaciais||{})]));
const svg=(tag,attrs)=>{const e=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));return e};
const title=(el,t)=>{const n=svg("title",{});n.textContent=t;el.append(n)};
const text=(id,t)=>{$(id).textContent=t};
const numero=n=>n==null?"—":fmt.format(n);
const nome=c=>nomes[c]||"Sem código reconhecido";
let zoom=1, centro=null;
const query=new URLSearchParams(location.search);
for(const [select,key] of [[mes,"mes"],[mun,"municipio"],[modo,"modo"]]){
  const v=query.get(key);if(v&&Array.from(select.options).some(o=>o.value===v))select.value=v;
}
function estado(){return DATA.periodos.find(p=>p.mes===mes.value)}
function view(){
  const [x,y,w,h]=DATA.viewbox;
  const cx=centro?.[0]??(x+w/2),cy=centro?.[1]??(y+h/2);
  const a=w/zoom,b=h/zoom;
  $("mapa").setAttribute("viewBox",[Math.max(x,Math.min(cx-a/2,x+w-a)),Math.max(y,Math.min(cy-b/2,y+h-b)),a,b].join(" "));
  $("zoom-in").disabled=zoom>=16;$("zoom-out").disabled=zoom<=1;
}
function selecionar(c){mun.value=c;centro=c?DATA.municipios[c].centro:null;atualizar(true)}
function escolherCelula(c){celula.value=c;centro=c?DATA.celulas[c].centro:null;atualizar(true)}
function linha(tbody,values,button){
  const tr=document.createElement("tr");
  values.forEach((v,i)=>{const td=document.createElement(i===0?"th":"td");
    if(i===0)td.scope="row";else td.className="num";
    if(i===0&&button){const b=document.createElement("button");b.type="button";b.textContent=v;b.addEventListener("click",button);td.append(b)}
    else td.textContent=v;
    tr.append(td);
  });tbody.append(tr);return tr;
}
function desenhar(p){
  const mapa=$("mapa"), d=p.diagnostico, camada=modo.value;
  mapa.replaceChildren();
  const base=svg("g",{}), symbols=svg("g",{});
  for(const [c,g] of Object.entries(DATA.municipios)){
    const path=svg("path",{d:g.path,"fill-rule":"evenodd",class:"mun"+(c===mun.value?" selected":"")});
    title(path,nome(c));path.addEventListener("click",()=>selecionar(c));base.append(path);
  }
  mapa.append(base);
  if(camada==="h3"&&d){
    for(const [c,v] of d.h3){
      const color=v===1?"#f7d19a":v<5?"#eea34a":v<10?"#d36a24":"#8c371c";
      const path=svg("path",{d:DATA.celulas[c].path,fill:color,class:"hex"+(celula.value===c?" selected":"")});
      title(path,c+" · "+numero(v)+" detecções");
      path.addEventListener("click",()=>escolherCelula(c));symbols.append(path);
    }
  } else {
    const valores=camada==="espacial"?(d?.espaciais||{}):p.inpe;
    for(const [c,v] of Object.entries(valores).sort((a,b)=>b[1]-a[1])){
      if(!v)continue;const [cx,cy]=DATA.municipios[c].centro;
      const el=svg("circle",{cx,cy,r:22*Math.sqrt(v/max),class:"symbol"});
      title(el,nome(c)+" · "+numero(v)+" detecções");symbols.append(el);
    }
  }
  mapa.append(symbols);
  mapa.setAttribute("aria-label","Mapa de "+p.mes+" — "+modo.selectedOptions[0].textContent+". Valores também na tabela.");
  $("legenda-h3").hidden=camada!=="h3";$("legenda-mun").hidden=camada==="h3";
  const leg=$("legenda-circulos");leg.replaceChildren();
  for(const [v,x] of [[max,35],[Math.max(1,Math.round(max/4)),105]]){
    const r=22*Math.sqrt(v/max);const e=svg("circle",{cx:x,cy:24,r,class:"symbol"});leg.append(e);
    const t=svg("text",{x,y:53,"text-anchor":"middle","font-size":"11",fill:"#536b61"});t.textContent=numero(v);leg.append(t);
  }
  view();
}
function atualizar(persistir=false){
  const p=estado(),d=p.diagnostico;
  for(const o of modo.options)o.disabled=o.value!=="inpe"&&!d;
  if(!d)modo.value="inpe";
  const h3mode=modo.value==="h3";
  $("celula-label").hidden=!h3mode;
  const old=celula.value;celula.replaceChildren(new Option("Todas as células",""));
  if(d&&h3mode){for(const [c,v] of [...d.h3].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])))celula.append(new Option(c+" · "+numero(v),c))}
  if(Array.from(celula.options).some(o=>o.value===old))celula.value=old;
  $("zoom-mun").disabled=!(h3mode&&celula.value||mun.value);
  const codigo=mun.value, v=p.inpe[codigo]||0, espacial=d?(d.espaciais[codigo]||0):null;
  text("total",numero(p.total));text("mapavel",numero(modo.value==="inpe"?p.total-p.sem_codigo_reconhecido:modo.value==="espacial"?p.total-d.sem_atribuicao:p.total));
  text("divergencias",numero(d?(d.comparacao.divergencia||0):null));text("disponibilidade",d?"Verificado":"Não disponível");
  text("status",p.mes+" · "+(p.sintetico?"dados sintéticos":"AQUA_M-T · UTC")+" · "+(modo.value==="inpe"?"município informado, sem reatribuição":modo.value==="espacial"?"interior único da malha 2025":"contagem por célula H3 r6"));
  text("selecao",codigo?nome(codigo)+" · "+numero(v)+" informadas / "+numero(espacial)+" atribuídas espacialmente":"Selecione um município no mapa ou na lista.");
  $("link-detalhe").href="index.html?mes="+encodeURIComponent(p.mes)+(codigo?"&municipio="+encodeURIComponent(codigo):"");
  $("link-execucao").href="resultados/"+p.execucao_sha256+"/manifesto.json";
  text("execucao",p.execucao_sha256);text("snapshot",p.snapshot_sha256);text("diagnostico",d?.sha256||"Não publicado");
  text("nao-mapeados",numero(p.sem_codigo_reconhecido)+" sem código municipal reconhecido na origem; "+numero(d?.sem_atribuicao)+" sem atribuição espacial única. O total do mês permanece "+numero(p.total)+".");
  const tabela=$("municipios-tabela");tabela.replaceChildren();
  for(const [c,n] of Object.entries(p.inpe).sort((a,b)=>b[1]-a[1]||nome(a[0]).localeCompare(nome(b[0]),"pt-BR"))){
    const tr=linha(tabela,[nome(c),numero(n),numero(d?(d.espaciais[c]||0):null)],()=>selecionar(c));
    if(c===codigo)tr.className="current";
  }
  $("diagnostico-painel").hidden=!d;$("diagnostico-ausente").hidden=Boolean(d);
  if(d){
    const classes=$("classes");classes.replaceChildren();
    const labels={correspondencia:"Correspondência",divergencia:"Divergência",nao_comparavel:"Não comparável — fora da malha",ambiguo_fronteira:"Fronteira exata",indeterminado_topologia:"Conflito topológico",origem_ausente:"Origem ausente",origem_nao_reconhecida:"Origem não reconhecida"};
    for(const [k,label] of Object.entries(labels))linha(classes,[label,numero(d.comparacao[k]||0)]);
    const pares=$("pares");pares.replaceChildren();
    for(const [a,b,n] of [...d.pares_divergentes].sort((a,b)=>b[2]-a[2]))linha(pares,[nome(a)+" → "+nome(b),numero(n)]);
    $("pares-vazio").hidden=d.pares_divergentes.length>0;
    const dist=$("distancias");dist.replaceChildren();$("distancia-ausente").hidden=Boolean(d.distancias);
    if(d.distancias){for(const [r,n] of Object.entries(d.distancias.ate_m).sort((a,b)=>Number(a[0])-Number(b[0])))linha(dist,["Até "+numero(Number(r))+" m",numero(n)]);
      text("distancia-resumo","Mediana das divergências: "+numero(d.distancias.mediana_divergencias_m)+" m; máxima: "+numero(d.distancias.maxima_divergencias_m)+" m.");
    }else text("distancia-resumo","");
    text("crs",d.crs_origem_declarado+" — declarado, não autenticado");
    const cell=d.h3.find(x=>x[0]===celula.value);
    text("celula-detalhe",h3mode?(cell?cell[0]+" · "+numero(cell[1])+" detecções":numero(d.h3.length)+" células ocupadas; selecione uma no mapa ou lista."):"");
  }else {text("celula-detalhe","");text("crs","Não disponível")}
  desenhar(p);
  if(persistir){const u=new URL(location.href);u.searchParams.set("mes",p.mes);u.searchParams.set("modo",modo.value);if(codigo)u.searchParams.set("municipio",codigo);else u.searchParams.delete("municipio");try{history.replaceState(null,"",u)}catch{}}
}
for(const control of [mes,modo,mun,celula,$("zoom-mun"),$("zoom-reset")])control.disabled=false;
mes.addEventListener("change",()=>{celula.value="";atualizar(true)});
modo.addEventListener("change",()=>{celula.value="";atualizar(true)});
mun.addEventListener("change",()=>selecionar(mun.value));
celula.addEventListener("change",()=>escolherCelula(celula.value));
$("zoom-in").addEventListener("click",()=>{zoom=Math.min(16,zoom*2);view()});
$("zoom-out").addEventListener("click",()=>{zoom=Math.max(1,zoom/2);view()});
$("zoom-reset").addEventListener("click",()=>{zoom=1;centro=null;view()});
$("zoom-mun").addEventListener("click",()=>{const g=modo.value==="h3"&&celula.value?DATA.celulas[celula.value]:DATA.municipios[mun.value];if(!g)return;const [a,b,c,d]=g.bounds;const [,,w,h]=DATA.viewbox;zoom=Math.max(1,Math.min(16,w/Math.max(1,c-a)/1.3,h/Math.max(1,d-b)/1.3));centro=g.centro;view()});
if(mun.value)centro=DATA.municipios[mun.value].centro;
atualizar();
""".strip()

PAGINA = Template("""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="$csp"><title>Mapa territorial · Rastro de Território</title><style>$css</style></head>
<body><a class="skip" href="#conteudo">Pular para o conteúdo</a><header><strong>RT / OBSERVATÓRIO</strong><a href="index.html">Voltar ao painel de análise</a></header>
<main id="conteudo"><h1>Mapa territorial</h1><p class="intro">Explore as detecções de fogo no Amazonas por município informado, atribuição espacial e células H3. Malha IBGE 2025; série AQUA_M-T em UTC.</p>
<div class="filters"><label>Mês<select id="mes" disabled>$meses</select></label><label>Camada<select id="modo" disabled><option value="inpe">Informado · INPE</option><option value="espacial">Espacial · IBGE</option><option value="h3">Grade H3 · r6</option></select></label><label>Município<select id="municipio" disabled><option value="">Todos</option>$opcoes</select></label><label id="celula-label" hidden>Célula H3<select id="celula" disabled></select></label></div>
<div class="cards"><div class="metric"><span>Detecções no mês</span><strong id="total">—</strong></div><div class="metric"><span>Representadas na camada</span><strong id="mapavel">—</strong></div><div class="metric"><span>Divergências</span><strong id="divergencias">—</strong></div><div class="metric"><span>Diagnóstico espacial</span><strong id="disponibilidade">—</strong></div></div>
<p id="status" class="status" role="status" aria-live="polite">Selecione um mês para explorar.</p>
<div class="layout"><article class="panel"><div class="map-head"><h2>Distribuição territorial</h2><div class="zoom"><button id="zoom-in" disabled aria-label="Ampliar">+</button><button id="zoom-out" disabled aria-label="Reduzir">−</button><button id="zoom-mun" type="button" disabled>Seleção</button><button id="zoom-reset" type="button" disabled>Visão geral</button></div></div>
<svg id="mapa" role="img" aria-label="Mapa territorial; dados disponíveis em tabela" viewBox="$viewbox"></svg>
<div class="legend" id="legenda-mun">Área do círculo proporcional à contagem, escala fixa entre meses <svg id="legenda-circulos" viewBox="0 0 155 59" aria-label="Exemplos de tamanhos de círculos"></svg></div>
<div class="legend" id="legenda-h3" hidden><span><i class="swatch c1"></i>1</span><span><i class="swatch c2"></i>2–4</span><span><i class="swatch c3"></i>5–9</span><span><i class="swatch c4"></i>10 ou mais</span><span>detecções por célula</span></div>
<p class="detail" id="selecao" aria-live="polite">Selecione um município para ver as contagens.</p><p class="note" id="celula-detalhe" aria-live="polite"></p><p class="note" id="nao-mapeados"></p>
<p class="note">Polígonos simplificados apenas para exibição; os círculos não são locais de focos. Células H3 podem cruzar limites municipais. Nenhuma camada indica área queimada, risco ou precisão posicional.</p>
<a id="link-detalhe" href="index.html">Abrir série diária no painel</a></article>
<article class="panel"><h2>Municípios</h2><p class="note">Valores absolutos; zero significa ausência de registros no recorte, com cobertura desconhecida. Use a lista ou os botões na tabela para selecionar.</p><div class="table-scroll"><table><caption>Contagens informadas e atribuídas a interiores únicos</caption><thead><tr><th scope="col">Município</th><th scope="col" class="num">INPE</th><th scope="col" class="num">Espacial</th></tr></thead><tbody id="municipios-tabela"></tbody></table></div></article></div>
<noscript><p class="alert">O mapa interativo requer JavaScript. Os totais mensais, arquivos e o painel original continuam acessíveis.</p></noscript>
<section class="panel"><h2>Diagnóstico da atribuição municipal</h2><p class="note">Divergência não prova erro do INPE; versão da malha, datum não confirmado e precisão do sensor podem influir. Não se corrige o dado original.</p><p id="diagnostico-ausente">Diagnóstico espacial não disponível para este mês.</p>
<div id="diagnostico-painel" hidden><div class="layout"><div><h3>Comparação</h3><table><thead><tr><th scope="col">Classe</th><th scope="col" class="num">Detecções</th></tr></thead><tbody id="classes"></tbody></table><h3>Origem → atribuição espacial</h3><p id="pares-vazio">Nenhuma divergência neste mês.</p><div class="table-scroll"><table><thead><tr><th scope="col">Par de municípios</th><th scope="col" class="num">Detecções</th></tr></thead><tbody id="pares"></tbody></table></div></div>
<div><h3>Distância auxiliar à divisa</h3><p class="note">Contagens cumulativas de divergências até cada raio. Distância planar em EPSG:5880; não é limite científico de incerteza nem distância até o município informado.</p><p id="distancia-ausente">Distâncias não publicadas.</p><table><thead><tr><th scope="col">Raio exploratório</th><th scope="col" class="num">Divergências</th></tr></thead><tbody id="distancias"></tbody></table><p id="distancia-resumo" class="note"></p></div></div></div></section>
<section class="panel"><h2>Resumo de todos os meses</h2><div class="table-scroll"><table><caption>Números preservados das execuções, sem JavaScript</caption><thead><tr><th scope="col">Mês UTC</th><th scope="col" class="num">Total</th><th scope="col" class="num">Correspondências</th><th scope="col" class="num">Divergências</th><th scope="col" class="num">Outras classes</th></tr></thead><tbody>$resumo</tbody></table></div></section>
<section class="panel"><h2>Procedência e limites</h2><dl><dt>Execução</dt><dd><a id="link-execucao" href="catalogo.json"><code id="execucao">—</code></a></dd><dt>Snapshot</dt><dd><code id="snapshot">—</code></dd><dt>Diagnóstico</dt><dd><code id="diagnostico">—</code></dd><dt>CRS de origem</dt><dd id="crs">—</dd><dt>Malha IBGE 2025</dt><dd><code>$malha</code></dd><dt>Exibição</dt><dd>EPSG:5880 · simplificação de cobertura $tolerancia m · $vertices vértices após simplificação · diferença simétrica relativa máxima $diferenca%</dd></dl>
<p class="links"><a href="mapa.json" download>Dados cartográficos (JSON)</a><a href="mapa-manifesto.json" download>Manifesto e hashes</a><a href="catalogo.json" download>Catálogo original</a></p>
<p class="note">Fonte dos registros: INPE / Programa Queimadas (dados derivados CC BY-SA 4.0). Limites: IBGE, Malhas Municipais 2025; simplificação e projeção realizadas neste projeto. Limites derivados do IBGE, CC BY 4.0. A MMD não possui escala única definida; não utilizar para delimitação legal ou cadastral. Referências: <a href="https://data.inpe.br/queimadas/faq/" rel="noreferrer">INPE</a> · <a href="https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html" rel="noreferrer">IBGE</a> · <a href="https://www.ibge.gov.br/biblioteca/visualizacao/livros/liv102268.pdf" rel="noreferrer">Nota metodológica 01/2026</a>. Hashes conferem integridade, não autenticam a origem científica.</p></section>
</main><footer>Rastro de Território · mapa estático, sem rastreamento e sem conexões automáticas.</footer><script type="application/json" id="dados-mapa">$dados</script><script>$js</script></body></html>""")


def renderizar(dados):
    # JSON inerte embutido e protegido contra fechamento de script/HTML.
    bruto = json.dumps(
        dados, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    esc = html.escape
    meses = dados["periodos"]
    opcoes = "".join(
        f'<option value="{esc(p["mes"], quote=True)}"{" selected" if i == len(meses) - 1 else ""}>{esc(p["mes"])}</option>'
        for i, p in enumerate(meses)
    )
    municipios = "".join(
        f'<option value="{esc(c, quote=True)}">{esc(v["nome"])}</option>'
        for c, v in sorted(
            dados["municipios"].items(), key=lambda item: item[1]["nome"]
        )
    )
    linhas = []
    for p in meses:
        d = p["diagnostico"]
        a = d["comparacao"].get("correspondencia", 0) if d else None
        b = d["comparacao"].get("divergencia", 0) if d else None
        outros = p["total"] - a - b if d else None
        valores = [p["total"], a, b, outros]
        linhas.append(
            f'<tr><th scope="row">{esc(p["mes"])}{" (sintético)" if p["sintetico"] else ""}</th>'
            + "".join(
                f'<td class="num">{v if v is not None else "—"}</td>' for v in valores
            )
            + "</tr>"
        )
    csp = (
        f"default-src 'none'; script-src 'sha256-{_hash_csp(MAP_JS)}'; "
        f"style-src 'sha256-{_hash_csp(MAP_CSS)}'; connect-src 'none'; "
        "object-src 'none'; base-uri 'none'; form-action 'none'"
    )
    q = dados["qualidade"]
    return PAGINA.substitute(
        csp=esc(csp, quote=True),
        css=MAP_CSS,
        js=MAP_JS,
        dados=bruto,
        meses=opcoes,
        opcoes=municipios,
        resumo="".join(linhas),
        viewbox=" ".join(str(x) for x in dados["viewbox"]),
        malha=esc(dados["malha_sha256"]),
        tolerancia=q["tolerancia_m"],
        vertices=q["vertices_mapa"],
        diferenca=f"{100 * q['max_diferenca_simetrica_relativa']:.3f}",
    ).encode("utf-8")
