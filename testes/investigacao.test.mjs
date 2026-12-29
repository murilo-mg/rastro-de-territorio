import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {runInNewContext} from "node:vm";

const ler = f => readFileSync(new URL("../"+f, import.meta.url),"utf8");
const {M,I,S} = runInNewContext(["modelo","sinais","investigacao"].map(f=>ler("src/rastro/frontend/"+f+".js")).join("\n;\n")+"\n;({M:RastroModelo,I:RastroInvestigacao,S:RastroSinais})");
const c = JSON.parse(ler("site/catalogo.json"));
const mapa = JSON.parse(ler("site/index.html").match(/id="dados-atlas-mapa">(.+?)<\/script>/)[1]);
const evidencia = JSON.parse(ler("docs/evidencias/dia8.json"));
const estado = (q="",cat=c) => M.estadoInicial(cat,new URLSearchParams(q));
const normal = x => JSON.parse(JSON.stringify(x));
const executar = (cat=c,m=mapa,e=estado("",cat)) => I.espacial(cat,m,M.resumo(cat,e),e.codigo);

test("sensibilidade estadual coincide data por data com a conferência independente dos CSVs",()=>{
  const s=I.sensibilidade(c,estado());
  assert.equal(s.dias,evidencia.dias);
  assert.equal(s.avaliadosEmTodas,evidencia.avaliadosEmTodas);
  assert.equal(s.candidatos.length,32);
  for (const k of ["emTodas","variaveis","incompletos"]) assert.equal(s[k],evidencia.categorias[k]);
  const candidatos = normal(s.candidatos.map(d=>({data:d.data,n:d.n,picos:d.valores.map(v=>v.z===null?null:v.pico)})));
  candidatos.sort((a,b)=>a.data.localeCompare(b.data));
  assert.deepEqual(candidatos,evidencia.candidatos);
});
test("sensibilidade usa histórico anterior ao filtro e não confunde excluído com escore baixo",()=>{
  const a=I.sensibilidade(c,estado());
  for (const r of c.resultados) {
    const mes=I.sensibilidade(c,estado("mes="+r.mes));
    assert.deepEqual(normal(mes.candidatos),normal(a.candidatos.filter(d=>d.data.startsWith(r.mes))));
  }
  for(const d of a.candidatos) {
    assert.equal(d.avaliadas,d.valores.filter(v=>v.z!==null).length);
    assert.equal(d.picos,d.valores.filter(v=>v.pico).length);
  }
});
test("62 municípios: candidato deriva da mesma data e contagem na triagem original",()=>{
  for (const m of c.referencia_municipal) {
    const e=estado("municipio="+m.municipio_id), s=I.sensibilidade(c,e);
    assert.equal(s.candidatos.length,s.emTodas+s.variaveis+s.incompletos);
    const janelas=I.JANELAS.map(j=>new Map(S.triagem(c,e,j).picos.map(d=>[d.data,d.n])));
    assert.equal(s.candidatos.length,new Set(janelas.flatMap(d=>[...d.keys()])).size);
    for (const d of s.candidatos) for (const [i,j] of janelas.entries()) {
      assert.equal(d.valores[i].pico,j.has(d.data));
      if(j.has(d.data)) assert.equal(d.n,j.get(d.data));
    }
  }
});
test("para dados sintéticos, município desconhecido e matriz ausente, não inventa candidatos",()=>{
  const clone=structuredClone(c);
  clone.resultados=clone.resultados.slice(0,1);
  clone.resultados[0].sintetico=true;
  assert.equal(I.sensibilidade(clone,estado("",clone)).candidatos.length,0);
  assert.equal(I.sensibilidade(c,{...estado(),codigo:"9999999"}).candidatos.length,0);
  const copia=structuredClone(c);copia.resultados.at(-1).matriz_disponivel=false;
  assert.equal(I.sensibilidade(copia,estado("mes=2026-11&municipio=1303403",copia)).candidatos.length,0);
});
test("espacial: comparações, pares direcionados, raios e totais iguais aos dados publicados",()=>{
  const e=executar(), esp=evidencia.espacial;
  assert.equal(e.correspondencias,esp.comparacao.correspondencia);
  assert.equal(e.divergencias,esp.comparacao.divergencia);
  assert.equal(e.naoComparaveis,esp.comparacao.nao_comparavel);
  assert.equal(e.correspondencias+e.divergencias+e.naoComparaveis,13297);
  assert.deepEqual(normal(e.pares),esp.pares);
  assert.deepEqual(normal(e.distancias),esp.distancias);
  assert.equal(e.comDistancias,16);
});
test("filtro municipal preserva direção e bloqueia distâncias que não foram desagregadas",()=>{
  let totalEntrada=0,totalSaida=0;
  for (const m of c.referencia_municipal) {
    const codigo=m.municipio_id,d=executar(c,mapa,estado("municipio="+codigo));
    assert.equal(d.distancias,null);
    const pares=evidencia.espacial.pares.filter(p=>p.a===codigo||p.b===codigo);
    assert.deepEqual(normal(d.pares),pares);
    totalEntrada+=d.entradas;totalSaida+=d.saidas;
  }
  assert.equal(totalEntrada,121);assert.equal(totalSaida,121);
  assert.ok(executar(c,mapa,{...estado(),codigo:"9999999"}).motivo);
});
test("soma dos meses preserva os totais; falta de distância permite pares, mas bloqueia raio",()=>{
  let total=0,dist=0;
  for(const r of c.resultados) {
    const m=executar(c,mapa,estado("mes="+r.mes));
    total+=m.divergencias;dist+=m.distancias.find(x=>x.raio===1000).ate;
  }
  assert.equal(total,121);assert.equal(dist,62);
  const copia=structuredClone(mapa);copia.periodos_espaciais[0].diagnostico.distancias=null;
  const d=executar(c,copia);
  assert.equal(d.divergencias,121);assert.equal(d.distancias,null);assert.equal(d.comDistancias,15);
});
test("recusa ausência de mapa, lacuna, duplicação, soma inválida e dados incompatíveis",()=>{
  assert.ok(executar(c,null).motivo);
  const cat=structuredClone(c); cat.resultados.splice(1,1);
  assert.ok(executar(cat,mapa).motivo);
  for(const corromper of [
    m=>m.periodos_espaciais.push(m.periodos_espaciais[0]),
    m=>m.periodos_espaciais.pop(),
    m=>m.periodos_espaciais[0].diagnostico=null,
    m=>m.periodos_espaciais[0].diagnostico.comparacao.correspondencia++,
    m=>m.periodos_espaciais[0].diagnostico.comparacao.outra=0,
    m=>m.periodos_espaciais[0].diagnostico.pares_divergentes.push(m.periodos_espaciais[0].diagnostico.pares_divergentes[0]),
    m=>m.periodos_espaciais[0].diagnostico.pares_divergentes[0][1]="9999999",
    m=>m.periodos_espaciais[0].diagnostico.pares_divergentes[0][2]++,
    m=>m.periodos_espaciais[0].diagnostico.distancias.ate_m["250"]=99,
    m=>delete m.periodos_espaciais[0].diagnostico.distancias.ate_m["500"],
  ]) {
    const m=structuredClone(mapa);corromper(m);assert.ok(executar(c,m).motivo);
  }
  const x=structuredClone(c);x.resultados[0].recorte.satelite="OUTRO";
  assert.ok(executar(x,mapa).motivo);
});

test("semanas UTC completas correspondem à soma independente, com avisos explícitos",()=>{
  const s=I.semanas(c,estado());
  assert.deepEqual(normal(s.completas),evidencia.semanas);
  assert.equal(s.completas.length,69);
  assert.equal(s.parciais,2);
  assert.equal(s.invalidas,0);
  assert.equal(s.completas.filter(x=>x.avisos).length,3);
});
test("semanas respeitam limites do filtro e não completam lacunas nem matrizes inválidas",()=>{
  const me=I.semanas(c,estado("mes=2026-09"));
  assert.ok(me.completas.every(x=>x.inicio.startsWith("2026-09")&&x.fim.startsWith("2026-09")));
  const lacuna=structuredClone(c);lacuna.resultados=lacuna.resultados.filter(r=>r.mes!=="2026-09");
  const a=I.semanas(lacuna,estado("",lacuna));
  assert.ok(a.completas.every(x=>x.fim<"2026-09-01"||x.inicio>"2026-09-30"));
  const semMatriz=structuredClone(c);semMatriz.resultados.at(-1).matriz_disponivel=false;
  const b=I.semanas(semMatriz,estado("mes=2026-11&municipio=1303403",semMatriz));
  assert.equal(b.completas.length,0);
  assert.ok(b.invalidas>0);
});

test("categorias legítimas sem comparação são agregadas sem confundir divergências",()=>{
  const m=structuredClone(mapa), d=m.periodos_espaciais[0].diagnostico;
  const original=executar();
  for (const k of ["ambiguo_fronteira","indeterminado_topologia","origem_ausente","origem_nao_reconhecida"]) {
    d.comparacao.correspondencia--;
    d.comparacao[k]=1;
  }
  const e=executar(c,m);
  assert.equal(e.motivo,undefined);
  assert.equal(e.correspondencias,original.correspondencias-4);
  assert.equal(e.divergencias,original.divergencias);
  assert.equal(e.naoComparaveis,original.naoComparaveis+4);
  assert.deepEqual(normal(e.pares),normal(original.pares));
  assert.deepEqual(normal(e.distancias),normal(original.distancias));
  for (const invalido of [null,-1,0.5,"1"]) {
    d.comparacao.origem_ausente=invalido;
    assert.ok(executar(c,m).motivo);
  }
});
