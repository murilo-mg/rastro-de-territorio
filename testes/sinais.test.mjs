import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {runInNewContext} from "node:vm";

const ler = f => readFileSync(new URL("../" + f, import.meta.url),"utf8");
const {M,S} = runInNewContext(["modelo","sinais"].map(f=>ler("src/rastro/frontend/"+f+".js")).join("\n;\n")+"\n;({M:RastroModelo,S:RastroSinais})");
const c = JSON.parse(ler("site/catalogo.json"));
const mapa = JSON.parse(ler("site/index.html").match(/id="dados-atlas-mapa">(.+?)<\/script>/)[1]);
const estado = M.estadoInicial(c,new URLSearchParams());
const serie = (n=30) => Array.from({length:n},(_,i)=>({
  data:new Date(Date.UTC(2024,1,15+i)).toISOString().slice(0,10), n: i%2 ? 4 : 2,
}));
const local = x => JSON.parse(JSON.stringify(x));

test("mediana e MAD anteriores, sem a data alvo ou informação futura, inclusive em ano bissexto",()=>{
  const entrada=serie();
  entrada[14].n=10;
  const primeiro=S.avaliar(entrada,14)[14];
  assert.equal(primeiro.data,"2024-02-29");
  assert.equal(primeiro.mediana,3);
  assert.equal(primeiro.mad,1);
  assert.equal(primeiro.z,0.6745*7);
  assert.equal(primeiro.pico,true);
  entrada[15].n=20000;
  assert.deepEqual(S.avaliar(entrada,14)[14],primeiro);
  assert.equal(S.avaliar(entrada.slice(0,14),14).every(v=>v.z===null),true);
  assert.throws(()=>S.avaliar(entrada,1),/Janela/);
});
test("MAD zero, aviso, dia ausente e dados inválidos suspendem a classificação",()=>{
  const v=serie(35);
  v[0].bloqueio="aviso";
  assert.equal(S.avaliar(v,14)[14].motivo,"aviso");
  assert.equal(S.avaliar(v,14)[15].motivo,null);
  v[16].n=null;
  assert.equal(S.avaliar(v,14)[30].motivo,"dados");
  assert.equal(S.avaliar(v,14)[31].motivo,null);
  v.splice(16,1);
  assert.equal(S.avaliar(v,14)[29].motivo,"historico");
  assert.equal(S.avaliar(v,14)[30].motivo,null);
  const zeros=serie().map(d=>({...d,n:0}));
  zeros.at(-1).n=100;
  assert.equal(S.avaliar(zeros,14).at(-1).motivo,"constante");
  assert.equal(S.avaliar(zeros,14).at(-1).pico,false);
  assert.throws(()=>S.avaliar([v[1],v[1]],14),/Calendário/);
  assert.throws(()=>S.avaliar([{data:"2025-02-29",n:0}],14),/Calendário/);
});
test("cada janela preserva os 487 dias e o recorte não apaga a referência anterior",()=>{
  for (const [janela,avaliados,picos] of [[14,272,28],[28,226,16],[42,190,9]]) {
    const a=S.triagem(c,estado,janela);
    assert.equal(a.dias.length,487);
    assert.equal(a.avaliados,avaliados);
    assert.equal(a.picos.length,picos);
    assert.equal(Object.values(a.motivos).reduce((a,b)=>a+b)+avaliados,487);
    for(const r of c.resultados){
      const mes=S.triagem(c,{...estado,inicio:r.mes,fim:r.mes},janela);
      assert.deepEqual(mes.dias,a.dias.filter(d=>d.data.startsWith(r.mes)));
    }
  }
});
test("os 62 municípios conservam as contagens e a classificação tem justificativa",()=>{
  let total=0;
  for (const {municipio_id:codigo} of c.referencia_municipal) {
    const t=S.triagem(c,{...estado,codigo});
    assert.equal(t.dias.length,487);
    for(const d of t.dias){
      assert.ok(Number.isSafeInteger(d.n));
      assert.equal(d.motivo===null,Number.isFinite(d.z));
      if(d.pico) assert.ok(d.z>3.5);
      total+=d.n;
    }
  }
  assert.equal(total,13297);
});
test("não calcula para simulação, sensor diferente ou matriz ausente",()=>{
  for(const alterar of [r=>r.sintetico=true,r=>r.recorte.satelite="OUTRO",r=>r.matriz_disponivel=false]){
    const clone=structuredClone(c);
    alterar(clone.resultados.at(-1));
    const t=S.triagem(clone,{...estado,codigo:"1303403",inicio:"2026-11"});
    assert.equal(t.motivos.dados,30);
    assert.ok(t.dias.every(d=>d.n===null && !d.pico));
  }
});
test("recorrência considera meses distintos, permite intervalos e conserva centros e totais",()=>{
  const r=S.recorrencia(mapa,M.resumo(c,estado),"");
  assert.equal(r.ocupadas,3041);
  assert.equal(r.repetidas.length,1461);
  assert.equal(r.repetidas.filter(x=>x.meses.length>=3).length,649);
  assert.equal(r.repetidas.filter(x=>x.meses.length>=5).length,89);
  const original=JSON.parse(ler("site/mapa.json"));
  const freq=new Map();
  for(const p of original.periodos)for(const [id,n] of p.diagnostico.h3){
    const d=freq.get(id)??{meses:[],total:0};
    d.meses.push(p.mes);d.total+=n;freq.set(id,d);
  }
  for(const item of r.repetidas){
    assert.deepEqual(local(item.meses),freq.get(item.id).meses);
    assert.equal(item.total,freq.get(item.id).total);
    assert.deepEqual(item.centro,original.celulas[item.id].centro);
  }
});
test("diagnóstico incompleto, duplicidade, soma incorreta, município e lacuna ocultam a grade",()=>{
  const res=M.resumo(c,estado);
  assert.ok(S.recorrencia(mapa,res,"1303403").motivo);
  assert.ok(S.recorrencia(mapa,{...res,lacunas:1},"").motivo);
  assert.ok(S.recorrencia(null,res,"").motivo);
  assert.ok(S.recorrencia({...mapa,periodos_espaciais:null},res,"").motivo);
  assert.ok(S.recorrencia({...mapa,periodos_espaciais:[...mapa.periodos_espaciais,mapa.periodos_espaciais[0]]},res,"").motivo);
  assert.ok(S.recorrencia(mapa,{...res,resultados:[c.resultados[0]]},"").motivo);
  for(const alterar of [p=>p.diagnostico=null,p=>p.diagnostico.h3.push(p.diagnostico.h3[0]),p=>p.diagnostico.h3[0][1]++]){
    const clone=structuredClone(mapa);
    alterar(clone.periodos_espaciais[1]);
    assert.ok(S.recorrencia(clone,res,"").motivo);
  }
});

test("reprodução independente a partir dos CSVs estaduais coincide em cada data",()=>{
  const esperado=JSON.parse(ler("docs/evidencias/dia7.json"));
  for(const janela of [14,28,42]){
    const t=S.triagem(c,estado,janela);
    const oraculo=esperado.janelas[janela];
    assert.deepEqual(local(t.picos.map(d=>d.data).reverse()),oraculo.picos);
    assert.equal(t.avaliados,oraculo.avaliados);
    assert.deepEqual(local(t.motivos),{dados:0,...oraculo.exclusoes});
  }
});
