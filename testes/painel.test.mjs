import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const modelo = runInNewContext(ler("../src/rastro/frontend/modelo.js") + "\nRastroModelo");
const catalogo = JSON.parse(ler("../site/catalogo.json"));
const codigo = "1303403";
const estado = (q = "", c = catalogo) => modelo.estadoInicial(c, new URLSearchParams(q));
const local = (v) => JSON.parse(JSON.stringify(v));

test("Parintins: regressão dos dias municipais, ranking integral e pico", () => {
  const s = modelo.resumo(catalogo, estado("municipio=" + codigo));
  assert.equal(s.total, 247);
  assert.equal(s.dias, 52);
  assert.equal(s.ranking.find(g => g.codigo === codigo).pos, 16);
  assert.deepEqual(local(s.pico), {mes: "2026-11", n: 90});
  const filtrado = modelo.selecaoRanking(s.ranking, estado("municipio=" + codigo), "parintins", "nome", false);
  assert.equal(filtrado.lista.length, 1);
  assert.equal(filtrado.lista[0].pos, 16);
});

test("matrizes de todos os municípios e meses conservam as somas e os dias", () => {
  for (const r of catalogo.resultados) {
    for (const c of catalogo.referencia_municipal.map(m => m.municipio_id)) {
      const CSV = ler("../site/resultados/" + r.execucao_sha256 + "/por_municipio_dia.csv");
      const linhas = CSV.trim().split(/\r?\n/);
      const colunas = linhas.shift().split(",");
      const iCodigo = colunas.indexOf("municipio_id"), iTotal = colunas.indexOf("deteccoes");
      assert.ok(iCodigo >= 0 && iTotal >= 0, colunas.join(","));
      const diasCSV = linhas.map(s => s.split(",")).filter(v => v[iCodigo] === c).map(v => Number(v[iTotal]));
      const serie = modelo.serieDiaria(r, c);
      assert.equal(modelo.soma(serie), modelo.soma(diasCSV), r.mes + ":" + c);
      assert.equal(serie.filter(v => v > 0).length, diasCSV.filter(v => v > 0).length);
    }
  }
});

test("comparação anual usa exatamente os três meses equivalentes e fonte compatível", () => {
  const e = estado("inicio=2026-09&fim=2026-11&municipio=" + codigo);
  const s = modelo.resumo(catalogo, e);
  const a = modelo.comparacaoAnual(catalogo, e, s);
  assert.equal(a.atual, 189);
  assert.equal(a.anterior, 42);
  assert.equal(a.percentual, 350);
  assert.equal(a.inicio, "2025-09");
  const incompat = structuredClone(catalogo);
  incompat.resultados.find(r => r.mes === "2025-09").recorte.satelite = "OUTRO";
  assert.match(modelo.comparacaoAnual(incompat, e, s).motivo, /incompatíveis/);
});

test("mês ausente não vira zero; matriz indisponível difere de dia sem registro", () => {
  const c = structuredClone(catalogo);
  c.resultados = c.resultados.filter(r => r.mes !== "2026-10");
  const e = estado("inicio=2026-09&fim=2026-11&municipio=" + codigo, c);
  const s = modelo.resumo(c, e);
  assert.equal(s.lacunas, 1);
  assert.equal(s.total, 118);
  assert.ok(modelo.comparacaoAnual(c, e, s).motivo);
  assert.deepEqual(local(modelo.linhaTempo(c).find(x => x.lacuna)), {lacuna:true,inicio:"2026-10",fim:"2026-10",quantidade:1});
  const r = c.resultados.find(r => r.mes === "2026-11");
  r.matriz_disponivel = false; r.municipios_diarios = [];
  assert.equal(modelo.serieDiaria(r, codigo), null);
  assert.equal(modelo.resumo(c, e).dias, null);
  assert.equal(modelo.serieDiaria(r, "0000000").every(n => n === 0), true);
});

test("ranking exclui códigos não reconhecidos da posição; busca tolera acentos", () => {
  const c = structuredClone(catalogo);
  c.resultados[0].municipios.push({codigo:"9999999", deteccoes:100000}, {codigo:null,deteccoes:10000});
  const s = modelo.resumo(c, estado("", c));
  assert.equal(s.ranking[0].pos,1);
  assert.equal(s.ranking.find(g => g.codigo === "9999999").pos,null);
  assert.equal(s.ranking.find(g => g.codigo === modelo.SEM_CODIGO).pos,null);
  const busca = modelo.selecaoRanking(s.ranking, estado(), "apui", "total", false);
  assert.ok(busca.lista.some(g => g.nome === "Apuí"));
});

test("parâmetros inválidos não modificam o recorte; avisos de imagem são limitados ao período", () => {
  const e = estado("mes=erro&municipio=invalid&inicio=2026-11&fim=2025-08");
  assert.equal(e.codigo, "");
  assert.equal(e.inicio, "2025-08");
  const s = modelo.resumo(catalogo, estado("inicio=2026-07&fim=2026-08"));
  assert.equal(s.avisos.length, 3);
  assert.equal(modelo.resumo(catalogo, estado("mes=2026-11")).avisos.length, 0);
});

test("index publicado incorpora exatamente os dados e a geometria pública", () => {
  const html = ler("../site/index.html");
  const dados = JSON.parse(html.match(/<script type="application\/json" id="dados">([\s\S]*?)<\/script>/)[1]);
  const geo = JSON.parse(html.match(/<script type="application\/json" id="dados-atlas-mapa">([\s\S]*?)<\/script>/)[1]);
  const mapa = JSON.parse(ler("../site/mapa.json"));
  assert.deepEqual(dados, catalogo);
  assert.deepEqual(geo.municipios, mapa.municipios);
  assert.deepEqual(geo.viewbox, mapa.viewbox);
  assert.equal(geo.malha_sha256, mapa.malha_sha256);
  assert.deepEqual(Object.keys(geo).sort(), ["centros_h3", "crs_projecao", "edicao_malha", "escala_m_por_unidade", "malha_sha256", "municipios", "origem_projetada", "periodos_espaciais", "viewbox"]);
  assert.equal(geo.escala_m_por_unidade, mapa.qualidade.escala_m_por_unidade);
  assert.equal(geo.origem_projetada, null);
  assert.deepEqual(geo.periodos_espaciais.map(p => p.mes), mapa.periodos.map(p=>p.mes));
  for (const p of geo.periodos_espaciais) {
    const origem = mapa.periodos.find(x=>x.mes===p.mes).diagnostico;
    assert.deepEqual(p.diagnostico.h3, origem.h3);
    assert.deepEqual(p.diagnostico.espaciais, origem.espaciais);
    assert.equal(p.diagnostico.sem_atribuicao, origem.sem_atribuicao);
    assert.equal(p.diagnostico.sha256, origem.sha256);
    assert.deepEqual(p.diagnostico.comparacao, origem.comparacao);
    assert.deepEqual(p.diagnostico.pares_divergentes, origem.pares_divergentes);
    assert.deepEqual(p.diagnostico.distancias, origem.distancias);
  }
  assert.ok(Buffer.byteLength(html) < 1024 * 1024);
});

test("integração do controlador: eventos e nós DOM (simulação, não layout de navegador)", () => {
  class No {
    constructor(tag = "div") {
      this.tag = tag; this.children = []; this.attrs = {}; this.dataset = {};
      this.value = ""; this.textContent = ""; this.events = {}; this.hidden = false;
      this.classes = new Set();
      this.classList = {toggle: (c, ativo) => ativo ? this.classes.add(c) : this.classes.delete(c)};
    }
    setAttribute(k,v) { this.attrs[k] = String(v); }
    removeAttribute(k) { delete this.attrs[k]; }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren() { this.children = []; }
    addEventListener(k, fn) { this.events[k] = fn; }
    dispatch(k, value) { if (value !== undefined) this.value = value; this.events[k]?.({target:this}); }
    focus() { this.focused=true; }
    getBoundingClientRect() { return {left:0, top:0, width:600, height:440}; }
    querySelector() { return null; }
  }
  const html = ler("../site/index.html");
  const ids = new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(m => [m[1], new No()]));
  const mapa = JSON.parse(html.match(/<script type="application\/json" id="dados-atlas-mapa">([\s\S]*?)<\/script>/)[1]);
  ids.get("dados").textContent = JSON.stringify(catalogo);
  ids.get("dados-atlas-mapa").textContent = JSON.stringify(mapa);
  ids.get("ordenar-ranking").value = "total";
  const rows = catalogo.resultados.map(r => Object.assign(new No("tr"), {dataset:{mes:r.mes}}));
  const document = {getElementById: id => ids.get(id), createElement: t => new No(t),
    createElementNS: (_, t) => new No(t), querySelectorAll: () => rows, addEventListener() {}};
  let url, tick;
  runInNewContext(ler("../src/rastro/frontend/modelo.js")+"\n;\n"+ler("../src/rastro/frontend/cartografia.js")+"\n;\n"+ler("../src/rastro/frontend/sinais.js")+"\n;\n"+ler("../src/rastro/frontend/investigacao.js")+"\n;\n"+ler("../src/rastro/frontend/painel.js"), {
    document, URLSearchParams, location:{search:"?municipio=1303403",pathname:"/index.html",hash:""},
    history:{replaceState: (_,__,v) => {url=v;}},
    setInterval: fn => {tick=fn; return 1;}, clearInterval: () => {tick=null;}, requestAnimationFrame: fn => {fn(); return 1;}, cancelAnimationFrame: () => {},
  });
  assert.equal(ids.get("met-total").textContent,"247");
  assert.equal(ids.get("met-dias").textContent,"52");
  assert.equal(ids.get("mapa-atlas").children[0].children.length,62);
  assert.equal(ids.get("diario-box").hidden,true);
  const atlas=ids.get("mapa-atlas");
  const antes=atlas.attrs.viewBox;
  ids.get("mapa-mais").dispatch("click");
  assert.notEqual(atlas.attrs.viewBox,antes);
  assert.match(ids.get("escala-metrica").attrs["aria-label"],/km/);
  ids.get("mapa-reset").dispatch("click");
  assert.equal(atlas.attrs.viewBox,antes);
  const barra = ids.get("serie-mensal").children.find(n => n.attrs["data-mes"]==="2026-11");
  barra.dispatch("pointerenter");
  assert.equal(ids.get("mapa-previa").hidden,false);
  assert.match(ids.get("mapa-recorte").textContent,/prévia/);
  assert.equal(ids.get("met-total").textContent,"247");
  barra.dispatch("pointerleave");
  assert.equal(ids.get("mapa-previa").hidden,true);
  ids.get("mapa-modo").dispatch("change","espacial");
  assert.match(ids.get("mapa-detalhe").textContent,/IBGE espacial/);
  assert.match(ids.get("mapa-diagnostico").textContent,/121 divergências/);
  ids.get("mapa-modo").dispatch("change","diferenca");
  assert.equal(ids.get("delta-legenda").hidden,false);
  assert.ok(atlas.children[1].children.every(n=>n.attrs.r==="0"));
  ids.get("mapa-modo").dispatch("change","inpe");
  assert.equal(ids.get("delta-legenda").hidden,true);
  ids.get("inicio").value="2026-09"; ids.get("fim").value="2026-11";
  ids.get("aplicar-intervalo").dispatch("click");
  assert.equal(ids.get("met-total").textContent,"189");
  assert.match(ids.get("comparativo-ano").textContent,/42/);
  assert.equal(rows.filter(r=>!r.hidden).length,3);
  ids.get("comparar").dispatch("change","1300706");
  assert.equal(ids.get("legenda-comparacao").hidden,false);
  ids.get("mes").dispatch("change","2026-11");
  assert.equal(ids.get("met-total").textContent,"90");
  assert.equal(ids.get("diario-box").hidden,false);
  assert.match(url,/mes=2026-11/);
  ids.get("mes-anterior").dispatch("click");
  assert.equal(ids.get("met-total").textContent,"71");
  ids.get("reproduzir").dispatch("click");
  assert.ok(tick);
  tick();
  assert.equal(ids.get("mes").value,"2026-11");
  assert.equal(tick,null);
  ids.get("municipio").dispatch("change","");
  ids.get("mes").dispatch("change","");
  assert.match(ids.get("sinais-resumo").textContent,/16 picos em 226/);
  assert.equal(ids.get("sensibilidade-todas").textContent,"9");
  assert.match(ids.get("divergencias-resumo").textContent,/121 divergências/);
  assert.equal(ids.get("divergencias-distancias").hidden,false);
  ids.get("raio-investigacao").dispatch("change","3000");
  assert.match(url,/raio=3000/);
  assert.match(ids.get("divergencias-raio").textContent,/3.000 m/);
  assert.equal(ids.get("picos-lista").children.length,16);
  assert.match(ids.get("h3-resumo").textContent,/1.461 de 3.041/);
  assert.equal(ids.get("h3-mapa").children.length,2);
  ids.get("minimo-h3").dispatch("change","5");
  assert.match(ids.get("h3-resumo").textContent,/89 de 3.041/);
  ids.get("janela-sinais").dispatch("change","14");
  assert.match(ids.get("sinais-resumo").textContent,/28 picos em 272/);
  assert.match(url,/janela=14&minimo=5/);
  ids.get("picos-lista").children[0].children[0].children[0].dispatch("click");
  assert.equal(ids.get("mes").value,"2026-11");
  assert.equal(ids.get("serie-diaria").focused,true);
  assert.equal(ids.get("h3-visual").hidden,true);
  assert.ok(ids.get("serie-diaria").children.some(el=>el.attrs.class==="barra-tempo dia-pico"));
});
