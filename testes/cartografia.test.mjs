import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const ler = p => readFileSync(new URL(p, import.meta.url), "utf8");
const C = runInNewContext(ler("../src/rastro/frontend/cartografia.js") + "\nRastroCartografia");
const M = runInNewContext(ler("../src/rastro/frontend/modelo.js") + "\nRastroModelo");
const catalogo = JSON.parse(ler("../site/catalogo.json"));
const mapa = JSON.parse(ler("../site/mapa.json"));
const b = mapa.viewbox;
const meses = catalogo.resultados.map(r=>r.mes);
const local = v => JSON.parse(JSON.stringify(v));
const total = m => [...m.values()].reduce((s,n)=>s+n,0);

test("câmera respeita limites de zoom, deslocamento e enquadramento", () => {
  let v = C.zoom(b,b,2,[500,350]);
  assert.equal(v[2],500);
  assert.equal(v[0],250);
  assert.equal(v[1],175);
  v = C.mover(b,v,1e6,-1e6);
  assert.equal(v[0],500);
  assert.equal(v[1],0);
  assert.deepEqual(local(C.zoom(b,v,0.001)),b);
  assert.equal(C.zoom(b,b,1000)[2],b[2]/12);
  const p=mapa.municipios["1303403"].bounds, z=C.enquadrar(b,p);
  assert.ok(z[0]<=p[0] && z[1]<=p[1] && z[0]+z[2]>=p[2] && z[1]+z[3]>=p[3]);
  assert.equal(z[2]/z[3],b[2]/b[3]);
  assert.deepEqual(local(C.enquadrar(b,[NaN,0,1,2])),b);
});

test("mira respeita letterbox e o zoom; barras vazias não recebem coordenadas", () => {
  const rect={left:20,top:10,width:600,height:300};
  const vista=[0,0,1000,1000];
  const a=C.ajuste(vista,rect);
  assert.equal(a.k,.3); assert.equal(a.x,170);
  assert.equal(C.ponto(vista,rect,30,100),null);
  assert.deepEqual(local(C.ponto(vista,rect,320,160)),[500,500]);
  const z=[400,200,200,200];
  assert.deepEqual(local(C.ponto(z,rect,320,160)),[500,300]);
});

test("escala métrica adapta a distância ao zoom; símbolos conservam área relativa", () => {
  const m=mapa.qualidade.escala_m_por_unidade;
  for (const k of [.3,.6,1.2,3,6]) {
    const s=C.escala(m,k);
    assert.ok(s.px>0 && s.px<=100+1e-9);
    assert.ok(Math.abs(s.metros-s.px*m/k)<1e-7);
  }
  assert.equal(C.escala(0,1),null);
  assert.equal(C.raioPx(0,100),0);
  assert.equal(C.raioPx(100,100),22);
  assert.equal(C.raioPx(25,100),11);
});

test("metadados antigos permitem somente distância relativa; origem registrada permite E/N", () => {
  const geo={viewbox:b,escala_m_por_unidade:mapa.qualidade.escala_m_por_unidade};
  const c=C.coordenadas(geo,[0,b[3]]);
  assert.deepEqual(local(c),{x:0,y:0,absoluto:false});
  assert.equal(C.coordenadas(geo,[100,100]).absoluto,false);
  const g={...geo,escala_m_por_unidade:1000,origem_projetada:[3500000,9800000]};
  assert.deepEqual(local(C.coordenadas(g,[10,20])),{x:3510000,y:9780000,absoluto:true});
  assert.equal(C.coordenadas({...geo,escala_m_por_unidade:null},[0,0]),null);
});

const periodos=mapa.periodos.map(p=>({mes:p.mes,diagnostico:p.diagnostico&&{espaciais:p.diagnostico.espaciais,sem_atribuicao:p.diagnostico.sem_atribuicao,divergencias:p.diagnostico.comparacao.divergencia||0}}));
test("todos os 16 meses: conserva detecções e divergências da atribuição espacial", () => {
  const grupos=M.gruposPeriodo(catalogo.resultados);
  const e=C.mapaDados(periodos,grupos,meses,"espacial");
  assert.equal(e.completo,true);
  assert.equal(total(e.grupos)+e.semAtribuicao,13297);
  assert.equal(e.divergencias,121);
  for (const r of catalogo.resultados) {
    const g=M.gruposPeriodo([r]), x=C.mapaDados(periodos,g,[r.mes],"espacial");
    assert.equal(total(x.grupos)+x.semAtribuicao,r.deteccoes,r.mes);
  }
});

test("diferenças locais não são divergências individuais; zera somente se dados completos", () => {
  const grupos=M.gruposPeriodo(catalogo.resultados);
  const d=C.mapaDados(periodos,grupos,meses,"diferenca");
  assert.equal(d.completo,true);
  for(const [c,n] of d.grupos) assert.equal(n,(d.espaciais.get(c)||0)-(grupos.get(c)||0));
  const ausente=periodos.slice(1);
  const sem=C.mapaDados(ausente,grupos,meses,"espacial");
  assert.equal(sem.completo,false);
  assert.equal(sem.grupos.size,0);
  assert.equal(C.mapaDados(ausente,grupos,meses,"inpe").grupos.get("1303403"),247);
  assert.deepEqual([-99,-10,-2,0,1,10,11].map(C.classeDiferenca),["neg3","neg2","neg1","neutra","pos1","pos2","pos3"]);
});

test("lacuna de calendário e diagnóstico duplicado impedem saldo espacial",()=>{
  const periodos = [{mes:"2025-08",diagnostico:{espaciais:{},sem_atribuicao:0,divergencias:0}},
                    {mes:"2025-10",diagnostico:{espaciais:{},sem_atribuicao:0,divergencias:0}}];
  const meses = periodos.map(p=>p.mes);
  assert.equal(C.mapaDados(periodos,new Map(),meses,"diferenca",3).completo,false);
  assert.equal(C.mapaDados([periodos[0],periodos[0]],new Map(),meses,"espacial").completo,false);
  assert.equal(C.mapaDados(periodos,new Map(),meses,"inpe",3).completo,true);
});
