import {test} from "node:test";
import assert from "node:assert/strict";
import {prepararAtlas, criarAtlas} from "../experimentos/maplibre/adapter.mjs";

const hash = "a".repeat(64);
const features = Array.from({length: 62}, (_, n) => {
  const id = String(n + 1300000);
  return {type: "Feature", id, properties: {municipio_id: id}, geometry: {
    type: "Polygon", coordinates: [[[-60,-3],[-59,-3],[-59,-2],[-60,-3]]]
  }};
});
const geo = {type: "FeatureCollection", malha_sha256: hash, features};
const mapa = {malha_sha256: hash};
const catalogo = {referencia_municipal: features.map(f => f.properties), resultados: [
  {mes: "2026-01", municipios: [{codigo: features[0].id, deteccoes: 2}]},
  {mes: "2026-02", municipios: [{codigo: features[0].id, deteccoes: 3}]}
]};

test("experimento confere identidade, IDs e limites geográficos", () => {
  assert.deepEqual(prepararAtlas(geo, catalogo, mapa), [[-60,-3],[-59,-2]]);
  assert.throws(() => prepararAtlas(geo, catalogo, {malha_sha256: "b".repeat(64)}), /incompatível/);
  const invalido = structuredClone(geo);
  invalido.features[0].geometry.coordinates[0][0][0] = 200;
  assert.throws(() => prepararAtlas(invalido, catalogo, mapa), /WGS84/);
  invalido.features[0] = invalido.features[1];
  assert.throws(() => prepararAtlas(invalido, catalogo, mapa), /identificador/);
});

test("adaptador troca estados por município e mês sem recriar geometria", () => {
  class Mapa {
    handlers = new Map(); states = new Map(); sources = [];
    addControl() {}
    on(evento, ...args) { this.handlers.set(evento, args.at(-1)); }
    addSource(id) { this.sources.push(id); }
    addLayer() {}
    setFeatureState({id}, estado) { this.states.set(id, {...this.states.get(id), ...estado}); }
    remove() { this.removido = true; }
  }
  const biblioteca = {Map: Mapa, NavigationControl: class {}, ScaleControl: class {}};
  const atlas = criarAtlas(biblioteca, "mapa", geo, catalogo, mapa);
  const id = features[0].id;
  atlas.map.handlers.get("load")();
  assert.equal(atlas.map.states.get(id).n, 5);
  atlas.atualizar("2026-01");
  assert.equal(atlas.map.states.get(id).n, 2);
  atlas.selecionar(id);
  assert.equal(atlas.map.states.get(id).selecionado, true);
  atlas.selecionar(features[1].id);
  assert.equal(atlas.map.states.get(id).selecionado, false);
  assert.deepEqual(atlas.map.sources, ["municipios"]);
  atlas.remover();
  assert.equal(atlas.map.removido, true);
});

test("adaptador rejeita polígono vazio, anel aberto e coordenadas incompletas",()=>{
  for(const coordinates of [[],[[[-60,-3],[-59,-3],[-59,-2],[-60,-2]]],[[[-60,-3],[-59],[-59,-2],[-60,-3]]]]){
    const invalido=structuredClone(geo);
    invalido.features[0].geometry.coordinates=coordinates;
    assert.throws(()=>prepararAtlas(invalido,catalogo,mapa), /vazio|Anel/);
  }
});
