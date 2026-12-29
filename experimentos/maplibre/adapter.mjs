// Experimento isolado: somente geometrias oficiais WGS84 verificadas.
export function prepararAtlas(geo, catalogo, mapa) {
  if (geo?.type !== "FeatureCollection" || !/^[a-f0-9]{64}$/.test(geo.malha_sha256)
      || geo.malha_sha256 !== mapa.malha_sha256 || geo.features?.length !== 62) {
    throw new Error("Malha GeoJSON incompatível com o mapa publicado");
  }
  const ref = new Set(catalogo.referencia_municipal.map(m => m.municipio_id));
  const ids = new Set(), bounds = [[Infinity, Infinity], [-Infinity, -Infinity]];
  for (const f of geo.features) {
    const id = f.properties?.municipio_id, g = f.geometry;
    if (!ref.has(id) || ids.has(id) || f.id !== id || !["Polygon", "MultiPolygon"].includes(g?.type)) {
      throw new Error("Feição ou identificador incompatível");
    }
    ids.add(id);
    const partes = g.type === "Polygon" ? [g.coordinates] : g.coordinates;
    if (!Array.isArray(partes) || !partes.length) throw new Error("Geometria vazia");
    for (const pol of partes) {
      if (!Array.isArray(pol) || !pol.length) throw new Error("Polígono vazio");
      for (const ring of pol) {
        if (!Array.isArray(ring) || ring.length < 4 ||
            ring.some(p => !Array.isArray(p) || p.length !== 2)) throw new Error("Anel inválido");
        for (const [x, y] of ring) {
          if (!Number.isFinite(x) || !Number.isFinite(y) || x < -180 || x > 180 || y < -90 || y > 90) {
            throw new Error("Coordenadas fora de WGS84");
          }
          bounds[0][0] = Math.min(bounds[0][0], x); bounds[0][1] = Math.min(bounds[0][1], y);
          bounds[1][0] = Math.max(bounds[1][0], x); bounds[1][1] = Math.max(bounds[1][1], y);
        }
        if (ring[0][0] !== ring.at(-1)[0] || ring[0][1] !== ring.at(-1)[1]) {
          throw new Error("Anel GeoJSON aberto");
        }
      }
    }
  }
  if (!Number.isFinite(bounds[0][0])) throw new Error("Malha vazia");
  return bounds;
}

export function criarAtlas(maplibre, container, geo, catalogo, dadosMapa, eventos = {}) {
  const bounds = prepararAtlas(geo, catalogo, dadosMapa);
  const map = new maplibre.Map({
    container, style: {version: 8, sources: {}, layers: [
      {id: "fundo", type: "background", paint: {"background-color": "#ecede5"}}
    ]}, bounds, fitBoundsOptions: {padding: 24, duration: 0},
    maxPitch: 0, dragRotate: false, pitchWithRotate: false,
  });
  let pronto = false, selecao = null;
  map.addControl(new maplibre.NavigationControl({showCompass: false}));
  map.addControl(new maplibre.ScaleControl({unit: "metric"}));
  function selecionar(id) {
    if (!pronto) return;
    if (selecao) map.setFeatureState({source: "municipios", id: selecao}, {selecionado: false});
    selecao = id;
    if (id) map.setFeatureState({source: "municipios", id}, {selecionado: true});
  }
  function atualizar(mes) {
    if (!pronto) return;
    const contagens = new Map();
    for (const r of catalogo.resultados.filter(r => !mes || r.mes === mes)) {
      for (const g of r.municipios) contagens.set(g.codigo, (contagens.get(g.codigo) || 0) + g.deteccoes);
    }
    for (const f of geo.features) map.setFeatureState({source: "municipios", id: f.id}, {n: contagens.get(f.id) || 0});
  }
  map.on("load", () => {
    map.addSource("municipios", {type: "geojson", data: geo, attribution: "Malha municipal IBGE 2025"});
    map.addLayer({id: "areas", type: "fill", source: "municipios", paint: {"fill-color": [
      "step", ["coalesce", ["feature-state", "n"], 0], "#dce3d9", 1, "#e1cbb2", 10, "#bd916e", 100, "#955638", 1000, "#623824"
    ], "fill-opacity": .83}});
    map.addLayer({id: "contornos", type: "line", source: "municipios", paint: {
      "line-color": ["case", ["boolean", ["feature-state", "selecionado"], false], "#152f28", "#748b7c"],
      "line-width": ["case", ["boolean", ["feature-state", "selecionado"], false], 3, 1],
    }});
    pronto = true; atualizar(""); eventos.pronto?.();
  });
  map.on("click", "areas", e => { const id = e.features?.[0]?.id; if (id) { selecionar(id); eventos.selecionar?.(id); } });
  map.on("mousemove", e => eventos.coordenadas?.(e.lngLat.lng, e.lngLat.lat));
  map.on("error", e => eventos.erro?.(e.error));
  return {map, selecionar, atualizar, remover: () => map.remove()};
}
