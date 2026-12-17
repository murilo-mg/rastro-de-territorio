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
