(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const ler = id => JSON.parse(byId(id).textContent);
  const dados = ler("dados-historicos"), fontes = ler("fontes-historicas"),
    geo = ler("geo-historica"), nomes = ler("nomes-historicos");
  const codigos = dados.codigos, meses = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho","Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"];
  const abreviar = ["JAN","FEV","MAR","ABR","MAI","JUN","JUL","AGO","SET","OUT","NOV","DEZ"];
  const fonte = byId("fonte"), freq = byId("frequencia"), ano = byId("ano"), mes = byId("mes"), municipio = byId("municipio");
  const mapa = byId("mapa"), grafico = byId("grafico"), ranking = byId("ranking");
  const reduzido = matchMedia("(prefers-reduced-motion: reduce)");
  const formato = new Intl.NumberFormat("pt-BR", {maximumFractionDigits:2});
  const fmt = (v, tipo = fonte.value) => v === null ? "—" : formato.format(tipo==="mapbiomas"? v/100 : v);
  const unidade = () => fonte.value === "inpe" ? "detecções" : "ha";
  const svg = (tag, attrs = {}, txt) => {
    const e = document.createElementNS("http://www.w3.org/2000/svg",tag);
    for(const [k,v] of Object.entries(attrs)) e.setAttribute(k,String(v));
    if(txt!==undefined) e.textContent=txt;
    return e;
  };
  const option = (el,v,t) => { const o=document.createElement("option"); o.value=v; o.textContent=t; el.append(o); };
  const ultimo=Math.max(...Object.keys(dados.inpe).map(Number),...Object.keys(dados.mapbiomas).map(Number));
  const anos=Array.from({length:ultimo-1985+1},(_,i)=>1985+i);
  for(const y of anos) option(ano,y,y);
  ano.value="2025";
  for(let m=1;m<=12;m++) option(mes,m,meses[m-1]);
  for(const c of codigos) option(municipio,c,nomes[c]);
  const idx = () => municipio.value === "0" ? 0 : codigos.indexOf(municipio.value)+1;
  function obter(tipo,y,m=0){
    const s=dados[tipo][y];
    if(!s) return {row:null, quantidade:0};
    if(tipo==="mapbiomas") return {row:m?s.mensal[m-1]:s.anual,quantidade:m?1:12};
    if(m) return {row:s[m-1],quantidade:s[m-1]===null?0:1};
    const validos=s.filter(r=>r!==null);
    return {row:validos.length?validos.reduce((a,b)=>a.map((v,i)=>v+b[i]),Array(64).fill(0)):null,quantidade:validos.length};
  }
  const limites={};
  for(const tipo of ["inpe","mapbiomas"]){
    limites[tipo]={};
    for(const escala of ["anual","mensal"]){
      let max=0;
      for(const y of anos) for(const m of escala==="anual"?[0]:meses.map((_,i)=>i+1)){
        const r=obter(tipo,y,m).row;
        if(r) max=Math.max(max,...r.slice(1,63));
      }
      limites[tipo][escala]=max;
    }
  }
  const atual = () => obter(fonte.value,+ano.value,freq.value==="mensal"?+mes.value:0);
  const periodo = () => freq.value==="anual"?ano.value:meses[+mes.value-1]+" de "+ano.value;
  const periodoCurto=()=>freq.value==="anual"?ano.value:abreviar[+mes.value-1]+" "+ano.value;
  function valorMunicipio(c){const r=atual().row; return r?r[codigos.indexOf(c)+1]:null;}
  function nomeAtual(){return idx()===0?"Amazonas":nomes[municipio.value];}
  function detalhe(c){byId("mapa-detalhe").textContent=c?nomes[c]+": "+fmt(valorMunicipio(c))+(valorMunicipio(c)===null?"":" "+unidade()):"Limites municipais de referência · IBGE";}
  function selecionar(c){parar();municipio.value=c;render(true);}
  function acionavel(e,acao){e.addEventListener("click",acao);e.addEventListener("keydown",ev=>{if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();acao();}});}
  const paths={},circles={},animacoes={};
  mapa.setAttribute("viewBox",geo.viewbox.join(" "));
  const [,,w,h]=geo.viewbox;
  for(let x=0;x<w;x+=100) mapa.append(svg("line",{x1:x,x2:x,y1:0,y2:h,class:"grade"}));
  for(let y=0;y<h;y+=100) mapa.append(svg("line",{x1:0,x2:w,y1:y,y2:y,class:"grade"}));
  for(const c of codigos){
    const p=svg("path",{d:geo.municipios[c].path,class:"limite",tabindex:0,role:"button","data-codigo":c});
    const titulo=svg("title");p.append(titulo);
    p.addEventListener("pointerenter",()=>detalhe(c));p.addEventListener("pointerleave",()=>detalhe(idx()===0?null:municipio.value));
    p.addEventListener("focus",()=>detalhe(c));p.addEventListener("blur",()=>detalhe(idx()===0?null:municipio.value));
    acionavel(p,()=>selecionar(municipio.value===c?"0":c));mapa.append(p);paths[c]=p;
  }
  for(const c of codigos){const [cx,cy]=geo.municipios[c].centro;const b=svg("circle",{cx,cy,r:0,class:"bolha","aria-hidden":true});mapa.append(b);circles[c]=b;}
  function desenharMapa(row,animar){
    byId("mapa-periodo").textContent=periodoCurto();
    const max=limites[fonte.value][freq.value];
    for(const [i,c] of codigos.entries()){
      const valor=row?row[i+1]:null,r=valor?Math.sqrt(valor/max)*46:0,p=paths[c],b=circles[c],prev=+b.getAttribute("r");
      const label=nomes[c]+": "+fmt(valor)+(valor===null?"":" "+unidade());
      p.firstChild.textContent=label;p.setAttribute("aria-label",label);
      p.setAttribute("aria-pressed",String(c===municipio.value));p.classList.toggle("selecionado",c===municipio.value);
      b.classList.toggle("destaque",c===municipio.value);
      if(animacoes[c]) animacoes[c].cancel();
      b.setAttribute("r",r.toFixed(3));
      if(animar&&!reduzido.matches&&r&&r!==prev&&typeof b.animate==="function")
        animacoes[c]=b.animate([{transform:"scale("+prev/r+")",opacity:prev?1:0},{transform:"scale(1)",opacity:1}],{duration:420,easing:"cubic-bezier(.2,.8,.2,1)"});
    }
    byId("mapa-legenda").textContent=row?"Área das bolhas proporcional ao valor municipal · escala fixa em toda a série (máximo "+fmt(max)+" "+unidade()+").":"Sem dados para o período selecionado · não equivale a zero.";
    detalhe(idx()===0?null:municipio.value);
  }
  let barras=[],chaveGrafico="",timer=null;
  function pontos(){
    return freq.value==="anual"?anos.map(y=>({y,m:0,...obter(fonte.value,y)})):
      meses.map((_,i)=>({y:+ano.value,m:i+1,...obter(fonte.value,+ano.value,i+1)}));
  }
  function desenharGrafico(animar){
    const ps=pontos(),i=idx(),anual=freq.value==="anual";
    byId("serie-titulo").textContent=anual?"Evolução anual":"Evolução mensal · "+ano.value;
    byId("serie-subtitulo").textContent=nomeAtual()+" · "+(fonte.value==="inpe"?"Detecções do satélite de referência":"Área queimada (hectares)")+" · selecione uma barra.";
    byId("serie-nota").textContent=fonte.value==="inpe"?"Mudança NOAA-12 → Aqua em julho de 2002; anos parciais têm cobertura incompleta.":"MapBiomas Fogo: a coleção disponível termina em 2025; o mês é uma estimativa.";
    const chave=[fonte.value,freq.value,municipio.value,anual?"":ano.value].join("/");
    if(chave!==chaveGrafico){
      chaveGrafico=chave;grafico.replaceChildren();barras=[];
      const mobile=matchMedia("(max-width: 580px)").matches,W=mobile?560:980,H=226,x0=65,y0=184,passo=(W-x0-10)/ps.length,largura=passo*.7;
      grafico.setAttribute("viewBox", "0 0 "+W+" "+H);
      const max=Math.max(1,...ps.map(p=>p.row?p.row[i]:0));
      for(let n=0;n<=3;n++){
        const y=y0-n*48;
        grafico.append(svg("line",{x1:x0,x2:W-6,y1:y,y2:y,class:"linha-grafico"}),svg("text",{x:x0-7,y:y+4,"text-anchor":"end",class:"eixo-texto"},fmt(Math.round(max*n/3))));
      }
      // Valores nulos e zeros são representados de forma distinta.
      for(const [j,p] of ps.entries()){
        const v=p.row?p.row[i]:null,x=x0+j*passo,alt=v===null?8:Math.max(1,v/max*144),ac=anual&&p.quantidade>0&&p.quantidade<12;
        const bar=svg("rect",{x:x+(passo-largura)/2,y:y0-alt,width:largura,height:alt,rx:1,class:"barra"+(v===null?" lacuna":ac?" parcial":"")});
        grafico.append(bar);barras.push({bar,p});
        if(animar&&!reduzido.matches&&v&&typeof bar.animate==="function") bar.animate([{transform:"scaleY(0.1)",opacity:.65},{transform:"scaleY(1)",opacity:1}],{duration:320,delay:Math.min(j*12,250),easing:"ease-out"});
        if(!anual||(j%5===0&&j<ps.length-2)||j===ps.length-1) grafico.append(svg("text",{x:x+passo/2,y:y0+18,"text-anchor":"middle",class:"eixo-texto"},anual?String(p.y):abreviar[j]));
        const label=(anual?String(p.y):meses[j])+" · "+fmt(v)+(v===null?" · sem dados":" "+unidade())+(ac?" · "+p.quantidade+"/12 meses":"");
        const hit=svg("rect",{x,y:18,width:passo,height:y0-13,class:"hit",tabindex:0,role:"button","aria-label":label});hit.append(svg("title",{},label));
        acionavel(hit,()=>{parar();ano.value=p.y;if(p.m)mes.value=p.m;render(false);});
        grafico.append(hit);barras[barras.length-1].hit=hit;
      }
    }
    for(const {bar,p,hit} of barras){const ativo=p.y===+ano.value&&(!p.m||p.m===+mes.value);bar.classList.toggle("ativa",ativo&&p.row!==null);hit.setAttribute("aria-pressed",String(ativo));}
  }
  function desenharResumo(r){
    const row=r.row,valor=row?row[idx()]:null,anual=freq.value==="anual";
    byId("territorio-label").textContent=nomeAtual().toLocaleUpperCase("pt-BR");
    byId("periodo-label").textContent=periodo();
    byId("indicador-label").textContent=fonte.value==="inpe"?"Detecções de fogo":"Área queimada estimada (ha)";
    byId("valor").textContent=fmt(valor);
    let nota;
    if(row===null) nota="Sem dados disponíveis. Não equivale a zero.";
    else if(fonte.value==="inpe") {
      nota=(anual?r.quantidade+"/12 meses disponíveis. ":"Mês disponível. ")+(+ano.value<2002?"NOAA-12.":+ano.value===2002?"Ano da transição NOAA-12 / Aqua.":"Aqua.");
      if(row[63]) nota+=" "+fmt(row[63])+" sem código municipal.";
    } else nota=anual?"Área anual oficial, em hectares.":"Área mensal estimada, em hectares.";
    byId("cobertura").textContent=nota;
    ranking.replaceChildren();
    if(!row){const li=document.createElement("li");li.textContent="Não há ranking sem dados.";ranking.append(li);return;}
    const top=codigos.map((c,j)=>({c,v:row[j+1]})).sort((a,b)=>b.v-a.v||a.c.localeCompare(b.c)).slice(0,5);
    for(const {c,v} of top){
      const li=document.createElement("li"),bt=document.createElement("button"),n=document.createElement("span"),num=document.createElement("b");
      bt.type="button";bt.setAttribute("aria-pressed",String(c===municipio.value));n.textContent=nomes[c];num.textContent=fmt(v);
      bt.append(n,num);bt.addEventListener("click",()=>selecionar(c));li.append(bt);ranking.append(li);
    }
  }
  function render(animar=false){
    byId("campo-mes").hidden=freq.value!=="mensal";
    const r=atual();desenharMapa(r.row,animar);desenharResumo(r);desenharGrafico(animar);
  }
  function parar(){if(timer!==null){clearInterval(timer);timer=null;}byId("play").setAttribute("aria-pressed","false");byId("play-icone").textContent="▶";byId("play-texto").textContent="Reproduzir";}
  function intervalo(){
    const set=pontos().filter(p=>p.row!==null);return set;
  }
  function tick(){
    const ps=intervalo(),m=freq.value==="mensal",i=ps.findIndex(p=>m?p.m===+mes.value:p.y===+ano.value);
    if(i===ps.length-1){parar();return;}
    const p=ps[i+1];if(!p){parar();return;}
    ano.value=p.y;if(m)mes.value=p.m;render(true);
  }
  byId("play").addEventListener("click",()=>{
    if(timer!==null){parar();return;}
    const ps=intervalo();if(!ps.length)return;
    const m=freq.value==="mensal",i=ps.findIndex(p=>m?p.m===+mes.value:p.y===+ano.value);
    if(i===ps.length-1||i<0){ano.value=ps[0].y;if(m)mes.value=ps[0].m;render(true);}
    byId("play").setAttribute("aria-pressed","true");byId("play-icone").textContent="Ⅱ";byId("play-texto").textContent="Pausar";timer=setInterval(tick,1150);
  });
  for(const e of [fonte,freq,ano,mes,municipio]) e.addEventListener("change",()=>{parar();render(true);byId("play").disabled=intervalo().length===0;});
  matchMedia("(max-width: 580px)").addEventListener("change",()=>{chaveGrafico="";render(false);});
  document.addEventListener("visibilitychange",()=>{if(document.hidden)parar();});
  for(const [n,item] of Object.entries(fontes.arquivos)){
    const li=document.createElement("li"),a=document.createElement("a");
    a.href=item.url;a.textContent=n.startsWith("mapbiomas")?(n.includes("mensal")?"MapBiomas mensal":"MapBiomas anual"):"INPE "+n.slice(0,4);
    li.append(a);byId("origens").append(li);
  }
  render(true);
})();
