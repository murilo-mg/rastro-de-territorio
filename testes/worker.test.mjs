import assert from "node:assert/strict";
import { test } from "node:test";
import worker from "../worker.mjs";

const catalogo = {
  versao_portal: 4,
  referencia_municipal: [
    { municipio_id: "1300086", nome: "Anamã" },
    { municipio_id: "1300060", nome: "Amaturá" },
  ],
  resultados: [
    {
      mes: "2025-08", deteccoes: 4, execucao_sha256: "a".repeat(64),
      snapshot_sha256: "b".repeat(64), recorte: { estado_id: 13, satelite: "AQUA_M-T" },
      municipios: [{ codigo: "1300060", deteccoes: 3 }, { codigo: "1300086", deteccoes: 1 }],
      dias: [["2025-08-01", 2], ["2025-08-02", 2]],
      municipios_diarios: [{ codigo: "1300086", valores: [1, 0] }],
    },
    {
      mes: "2025-10", deteccoes: 2, execucao_sha256: "c".repeat(64),
      snapshot_sha256: "d".repeat(64), recorte: { estado_id: 13, satelite: "AQUA_M-T" },
      municipios: [{ codigo: "1300060", deteccoes: 2 }],
      dias: [["2025-10-01", 2]], municipios_diarios: [],
    },
  ],
};

const env = {
  ASSETS: {
    async fetch(request) {
      const url = new URL(request.url);
      if (url.pathname === "/catalogo.json") {
        return new Response(JSON.stringify(catalogo), { status: 200 });
      }
      if (url.pathname.endsWith("/por_dia.csv")) {
        return new Response("dia_utc,deteccoes\n2025-08-01,2\n", { status: 200 });
      }
      return new Response("não encontrado", { status: 404 });
    },
  },
};

async function consultar(path, init = {}) {
  return worker.fetch(new Request(`https://rastro.example${path}`, init), env);
}

test("periodos e municípios entregam catálogo versionado com ETag", async () => {
  const r = await consultar("/api/v1/periodos");
  assert.equal(r.status, 200);
  assert.deepEqual((await r.json()).periodos.map(x => x.mes), ["2025-08", "2025-10"]);
  assert.match(r.headers.get("etag"), /^"[0-9a-f]{64}"$/);
  assert.equal(r.headers.get("x-content-type-options"), "nosniff");
  assert.equal(r.headers.get("permissions-policy"), "camera=(), microphone=(), geolocation=(), usb=()");
  const repetida = await consultar("/api/v1/periodos", { headers: { "If-None-Match": r.headers.get("etag") } });
  assert.equal(repetida.status, 304);
  const municipios = await consultar("/api/v1/municipios");
  assert.equal((await municipios.json()).municipios.length, 2);
  const schema = await consultar("/api/v1/openapi.json");
  assert.equal((await schema.json()).openapi, "3.1.0");
});

test("intervalo lista lacunas e nunca inventa mês zero", async () => {
  const r = await consultar("/api/v1/serie?inicio=2025-08&fim=2025-10&municipio_id=1300086");
  assert.equal(r.status, 200);
  const json = await r.json();
  assert.equal(json.meses_disponiveis[0].deteccoes, 1);
  assert.deepEqual(json.meses_sem_resultado, ["2025-09"]);
  assert.equal((await consultar("/api/v1/serie?inicio=2025-11&fim=2025-08")).status, 422);
  assert.equal((await consultar("/api/v1/serie?inicio=2000-01&fim=2025-08")).status, 422);
});

test("ranking pesquisável, série diária e download têm escopo limitado", async () => {
  const ranking = await consultar("/api/v1/meses/2025-08/municipios?busca=ana");
  assert.equal((await ranking.json()).grupos[0].codigo, "1300086");
  const serie = await consultar("/api/v1/meses/2025-08/serie?municipio_id=1300086");
  assert.deepEqual((await serie.json()).dias.map(d => d.deteccoes), [1, 0]);
  const csv = await consultar("/api/v1/meses/2025-08/downloads/por_dia.csv");
  assert.equal(csv.status, 200);
  assert.match(csv.headers.get("content-disposition"), /por_dia\.csv/);
  assert.equal((await consultar("/api/v1/meses/2025-08/downloads/original.csv")).status, 404);
});

test("API rejeita escrita e não habilita CORS", async () => {
  const escrita = await consultar("/api/v1/periodos", { method: "POST" });
  assert.equal(escrita.status, 405);
  assert.equal(escrita.headers.get("allow"), "GET, HEAD");
  const leitura = await consultar("/api/v1/status", { headers: { Origin: "https://outro.example" } });
  assert.equal(leitura.status, 200);
  assert.equal(leitura.headers.get("access-control-allow-origin"), null);
  const head = await consultar("/api/v1/periodos", { method: "HEAD" });
  assert.equal(head.status, 200);
  assert.equal(await head.text(), "");
});

test("série por código inválido responde 404 em vez de erro interno", async () => {
  for (const codigo of ["9999999", "1399999", "invalido"]) {
    const r = await consultar("/api/v1/serie?inicio=2025-08&fim=2025-10&municipio_id=" + codigo);
    assert.equal(r.status, 404);
    assert.equal((await r.json()).detail, "Código não consta da referência municipal");
  }
});

test("bindings distintos não compartilham o catálogo e falhas permitem nova tentativa", async () => {
  let buscas = 0;
  const outro = {ASSETS: {async fetch() {
    buscas++;
    if (buscas === 1) return new Response(null, {status: 503});
    return Response.json({...catalogo, resultados: catalogo.resultados.slice(0,1)});
  }}};
  const consultarOutro = () => worker.fetch(new Request("https://rastro.example/api/v1/periodos"), outro);
  assert.equal((await consultarOutro()).status, 500);
  assert.equal((await (await consultarOutro()).json()).periodos.length, 1);
  assert.equal((await (await consultar("/api/v1/periodos")).json()).periodos.length, 2);
  assert.equal((await (await consultarOutro()).json()).periodos.length, 1);
  assert.equal(buscas, 2);
});

test("série municipal incompleta não vira uma sequência de zeros", async () => {
  const path = "/api/v1/meses/2025-08/serie?municipio_id=1300060";
  assert.equal((await consultar(path)).status, 409);
  for (const valores of [[3], [-1,4], [0,0], null]) {
    const c = structuredClone(catalogo);
    c.resultados[0].municipios_diarios.push({codigo:"1300060",valores});
    const r = await worker.fetch(new Request("https://rastro.example"+path),
      {ASSETS: {fetch: async () => Response.json(c)}});
    assert.equal(r.status,409);
  }
});
