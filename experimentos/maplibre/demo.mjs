import {criarAtlas} from "./adapter.mjs";
const $ = id => document.getElementById(id);
async function ler(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(url + ": HTTP " + r.status);
  return r.json();
}
try {
  if (!globalThis.maplibregl) throw new Error("Instale MapLibre conforme docs/DIA_6.md");
  const [geo, catalogo, mapa] = await Promise.all([
    ler("atlas.geojson"), ler("../../site/catalogo.json"), ler("../../site/mapa.json")
  ]);
  const atlas = criarAtlas(globalThis.maplibregl, "mapa", geo, catalogo, mapa, {
    pronto: () => { $("mes").disabled = false; $("municipio").disabled = false; $("status").textContent = "Malha IBGE verificada pelo exportador; somente visualização experimental."; },
    selecionar: id => { $("municipio").value = id; },
    coordenadas: (x, y) => { $("coords").textContent = "Cursor WGS84: " + y.toFixed(3) + ", " + x.toFixed(3); },
    erro: e => { $("status").textContent = "Falha WebGL: " + e.message; }
  });
  for (const r of catalogo.resultados) $("mes").append(new Option(r.mes, r.mes));
  for (const m of catalogo.referencia_municipal) $("municipio").append(new Option(m.nome, m.municipio_id));
  $("mes").addEventListener("change", e => atlas.atualizar(e.target.value));
  $("municipio").addEventListener("change", e => atlas.selecionar(e.target.value));
} catch (e) {
  $("status").textContent = "Experimento indisponível: " + e.message + ". Use o painel principal.";
}
