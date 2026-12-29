"use strict";

// Matemática independente de DOM. As unidades do desenho não são graus.
const RastroCartografia = (() => {
  const MAX_ZOOM = 12;
  const clamp = (n, a, b) => Math.min(b, Math.max(a, n));

  function limitar(base, x, y, zoom) {
    const z = clamp(Number.isFinite(zoom) ? zoom : 1, 1, MAX_ZOOM);
    const [bx, by, bw, bh] = base;
    const w = bw / z, h = bh / z;
    return [clamp(Number.isFinite(x) ? x : bx, bx, bx + bw - w),
      clamp(Number.isFinite(y) ? y : by, by, by + bh - h), w, h];
  }

  function zoom(base, vista, fator, ancora = [vista[0] + vista[2] / 2, vista[1] + vista[3] / 2]) {
    if (!Number.isFinite(fator) || fator <= 0) return [...vista];
    const z = clamp(base[2] / vista[2] * fator, 1, MAX_ZOOM);
    const rx = clamp((ancora[0] - vista[0]) / vista[2], 0, 1);
    const ry = clamp((ancora[1] - vista[1]) / vista[3], 0, 1);
    return limitar(base, ancora[0] - rx * base[2] / z, ancora[1] - ry * base[3] / z, z);
  }

  function mover(base, vista, dx, dy) {
    return limitar(base, vista[0] + dx, vista[1] + dy, base[2] / vista[2]);
  }

  function enquadrar(base, bounds) {
    const [x1, y1, x2, y2] = bounds;
    if (![x1, y1, x2, y2].every(Number.isFinite) || x2 < x1 || y2 < y1) return [...base];
    const z = clamp(Math.min(base[2] / Math.max(1, (x2 - x1) * 1.36),
      base[3] / Math.max(1, (y2 - y1) * 1.36)), 1, MAX_ZOOM);
    return limitar(base, (x1 + x2) / 2 - base[2] / z / 2,
      (y1 + y2) / 2 - base[3] / z / 2, z);
  }

  // SVG xMidYMid meet: desconta barras laterais/superiores; nenhuma coordenada
  // é atribuída a uma posição fora da área efetivamente desenhada.
  function ajuste(vista, rect) {
    const k = Math.min(rect.width / vista[2], rect.height / vista[3]);
    if (!Number.isFinite(k) || k <= 0) return null;
    return {k, x: rect.left + (rect.width - vista[2] * k) / 2,
      y: rect.top + (rect.height - vista[3] * k) / 2};
  }

  function ponto(vista, rect, clientX, clientY) {
    const a = ajuste(vista, rect);
    if (!a || !Number.isFinite(clientX) || !Number.isFinite(clientY)) return null;
    const x = (clientX - a.x) / a.k, y = (clientY - a.y) / a.k;
    if (x < 0 || y < 0 || x > vista[2] || y > vista[3]) return null;
    return [vista[0] + x, vista[1] + y];
  }

  function escala(metrosPorUnidade, pxPorUnidade, maxPx = 100) {
    if (![metrosPorUnidade, pxPorUnidade, maxPx].every(v => Number.isFinite(v) && v > 0)) return null;
    const limite = maxPx * metrosPorUnidade / pxPorUnidade;
    const decimal = 10 ** Math.floor(Math.log10(limite));
    const metros = ([5, 2, 1].find(v => v * decimal <= limite) || 1) * decimal;
    return {metros, px: metros * pxPorUnidade / metrosPorUnidade};
  }

  function coordenadas(geo, pontoMapa) {
    const m = geo.escala_m_por_unidade;
    if (!pontoMapa || !Number.isFinite(m) || m <= 0) return null;
    const o = geo.origem_projetada;
    if (Array.isArray(o) && o.length === 2 && o.every(Number.isFinite)) {
      return {x: o[0] + pontoMapa[0] * m, y: o[1] - pontoMapa[1] * m, absoluto: true};
    }
    // Distâncias relativas ao canto inferior esquerdo da representação.
    // Não são coordenadas absolutas da projeção nem latitude/longitude.
    return {x: (pontoMapa[0] - geo.viewbox[0]) * m,
      y: (geo.viewbox[1] + geo.viewbox[3] - pontoMapa[1]) * m, absoluto: false};
  }

  function mapaDados(periodos, grupos, meses, modo, esperados = meses.length) {
    const selecionados = new Set(meses);
    const diagn = (periodos || []).filter(p => selecionados.has(p.mes) && p.diagnostico);
    const completo = esperados > 0 && selecionados.size === esperados && diagn.length === esperados
      && new Set(diagn.map(p => p.mes)).size === esperados;
    if (modo === "inpe") return {grupos, completo: true, diagnosticos: diagn.length};
    if (!completo) return {grupos: new Map(), completo: false, diagnosticos: diagn.length};
    const espaciais = new Map();
    let semAtribuicao = 0, divergencias = 0;
    for (const {diagnostico: d} of diagn) {
      semAtribuicao += d.sem_atribuicao;
      divergencias += d.divergencias;
      for (const [codigo, n] of Object.entries(d.espaciais)) espaciais.set(codigo, (espaciais.get(codigo) || 0) + n);
    }
    const valores = modo === "diferenca" ? new Map([...new Set([...espaciais.keys(), ...grupos.keys()])].map(c =>
      [c, (espaciais.get(c) || 0) - (grupos.get(c) || 0)])) : espaciais;
    return {grupos: valores, completo: true, diagnosticos: diagn.length, semAtribuicao, divergencias, espaciais};
  }

  function classeDiferenca(n) {
    if (n === 0) return "neutra";
    return (n < 0 ? "neg" : "pos") + (Math.abs(n) <= 2 ? "1" : Math.abs(n) <= 10 ? "2" : "3");
  }

  function raioPx(n, teto) {
    return Number.isFinite(n) && n > 0 && Number.isFinite(teto) && teto > 0 ? 22 * Math.sqrt(n / teto) : 0;
  }

  return Object.freeze({MAX_ZOOM, limitar, zoom, mover, enquadrar, ajuste, ponto, escala,
    coordenadas, mapaDados, classeDiferenca, raioPx});
})();
