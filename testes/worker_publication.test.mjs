import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import worker from "../worker.mjs";

const raiz = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../site");
const assets = {
  async fetch(request) {
    const url = new URL(request.url);
    const arquivo = path.resolve(raiz, `.${decodeURIComponent(url.pathname)}`);
    if (!arquivo.startsWith(raiz + path.sep)) return new Response("não encontrado", { status: 404 });
    try {
      const bytes = await readFile(arquivo);
      const tipo = arquivo.endsWith(".json") ? "application/json" : arquivo.endsWith(".csv") ? "text/csv" : "text/html";
      return new Response(request.method === "HEAD" ? null : bytes, {
        status: 200, headers: { "Content-Type": tipo, "Content-Length": String(bytes.length) },
      });
    } catch {
      return new Response("não encontrado", { status: 404 });
    }
  },
};

async function api(pathname) {
  return worker.fetch(new Request(`https://rastro.example${pathname}`), { ASSETS: assets });
}

test("publicação real fornece 16 meses sem lacunas e série municipal consistente", async () => {
  const periodos = await (await api("/api/v1/periodos")).json();
  assert.equal(periodos.periodos.length, 16);
  assert.equal(periodos.periodos[0].mes, "2025-08");
  assert.equal(periodos.periodos.at(-1).mes, "2026-11");

  const intervalo = await (await api("/api/v1/serie?inicio=2025-08&fim=2026-11")).json();
  assert.equal(intervalo.meses_disponiveis.length, 16);
  assert.deepEqual(intervalo.meses_sem_resultado, []);

  const mes = "2026-11";
  const ranking = await (await api(`/api/v1/meses/${mes}/municipios?limite=1`)).json();
  assert.equal(ranking.grupos.length, 1);
  const codigo = ranking.grupos[0].codigo;
  assert.ok(codigo);
  const serie = await (await api(`/api/v1/meses/${mes}/serie?municipio_id=${codigo}`)).json();
  assert.equal(serie.dias.length, 30);
  assert.equal(serie.dias.reduce((total, dia) => total + dia.deteccoes, 0), ranking.grupos[0].deteccoes);
});

test("download público aponta para o artefato versionado do mês", async () => {
  const r = await api("/api/v1/meses/2026-11/downloads/por_dia.csv");
  assert.equal(r.status, 200);
  assert.match(r.headers.get("content-disposition"), /por_dia\.csv/);
  assert.match(await r.text(), /^dia_utc,deteccoes/m);
});

test("mapa publicado é consistente com catálogo e manifesto sem dados individuais", async () => {
  const { createHash } = await import("node:crypto");
  const sha = bytes => createHash("sha256").update(bytes).digest("hex");
  const [raw, html, catalogo, manifesto] = await Promise.all(
    ["mapa.json", "mapa.html", "catalogo.json", "mapa-manifesto.json"].map(n => readFile(path.join(raiz,n)))
  );
  const mapa = JSON.parse(raw), cat = JSON.parse(catalogo), meta = JSON.parse(manifesto);
  assert.equal(mapa.versao, 1);
  assert.equal(mapa.catalogo_sha256, sha(catalogo));
  assert.equal(meta.catalogo_sha256, mapa.catalogo_sha256);
  for (const [nome, bytes] of [["mapa.json",raw],["mapa.html",html]]) {
    assert.deepEqual(meta.arquivos[nome], { sha256: sha(bytes), bytes: bytes.length });
    assert.ok(bytes.length < 8 * 1024**2);
  }
  assert.equal(Object.keys(mapa.municipios).length,62);
  assert.deepEqual(mapa.periodos.map(p=>p.mes),cat.resultados.map(p=>p.mes));
  for(const p of mapa.periodos){
    const r=cat.resultados.find(r=>r.mes===p.mes);
    assert.equal(p.execucao_sha256,r.execucao_sha256);
    assert.equal(p.total,r.deteccoes);
    assert.equal(Object.values(p.inpe).reduce((a,b)=>a+b,0)+p.sem_codigo_reconhecido,p.total);
    if(p.diagnostico)assert.equal(p.diagnostico.h3.reduce((a, [,n])=>a+n,0),p.total);
  }
  assert.ok(!raw.toString().includes('"source_id"'));
  const dados = html.toString().match(/<script type="application\/json" id="dados-mapa">([\s\S]*?)<\/script>/)[1];
  assert.deepEqual(JSON.parse(dados),mapa);
});

test("CSP HTTP contempla portal, mapa e caderno sem unsafe-inline ou rede", async () => {
  const { createHash } = await import("node:crypto");
  const csp = (await readFile(path.join(raiz,"_headers"),"utf8")).split("\n").find(l=>l.includes("Content-Security-Policy:"));
  assert.ok(csp.includes("connect-src 'none'"));
  assert.ok(!csp.includes("unsafe-inline"));
  const catalogo=JSON.parse(await readFile(path.join(raiz,"catalogo.json"),"utf8"));
  for(const nome of ["index.html","mapa.html","historico/index.html",`cadernos/${catalogo.resultados[0].execucao_sha256}.html`]){
    const html=await readFile(path.join(raiz,nome),"utf8");
    for(const regex of [/<script>([\s\S]*?)<\/script>/,/<style>([\s\S]*?)<\/style>/]){
      const conteudo=html.match(regex)[1];
      assert.ok(csp.includes("sha256-"+createHash("sha256").update(conteudo).digest("base64")),nome);
    }
  }
});
