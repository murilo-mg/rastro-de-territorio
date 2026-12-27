"use strict";

(() => {
  const M = RastroModelo;
  const $ = id => document.getElementById(id);
  const catalogo = JSON.parse($("dados").textContent);
  const mapa = JSON.parse($("dados-atlas-mapa").textContent);
  const resultados = catalogo.resultados;
  const meses = resultados.map(r => r.mes);
  const labels = M.nomes(catalogo);
  const nome = c => labels.get(c) ?? "Amazonas";
  const estado = M.estadoInicial(catalogo, new URLSearchParams(location.search));
  const slots = M.linhaTempo(catalogo);
  const svg = (tag, atributos, legenda) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(atributos)) el.setAttribute(k, String(v));
    if (legenda !== undefined) el.textContent = legenda;
    return el;
  };
  const texto = (id, valor) => { $(id).textContent = valor; };
  const visivel = (id, sim) => { $(id).hidden = !sim; };
  const add = (el, tag, attrs, label) => {
    const novo = svg(tag, attrs, label);
    el.append(novo);
    return novo;
  };
  const acionavel = (el, label, fn) => {
    el.setAttribute("role", "button");
    el.setAttribute("tabindex", "0");
    el.setAttribute("aria-label", label);
    el.addEventListener("click", fn);
    el.addEventListener("keydown", e => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); }
    });
  };
  let expandido = false, timer = null, resumo;
  const totCatalogo = M.gruposPeriodo(resultados);
  const maxMapa = Math.max(1, ...totCatalogo.values());
  const raio = n => 34 * Math.sqrt(n / maxMapa);
  const caminho = h => "resultados/" + h + "/";
  const controles = ["municipio", "mes", "inicio", "fim", "aplicar-intervalo", "ultimos-tres", "comparar", "busca-municipio", "ordenar-ranking", "ranking-expandir", "evidencia-mes", "tempo-mes", "reproduzir"];

  function atualizarURL() {
    const q = new URLSearchParams();
    if (estado.inicio === estado.fim) q.set("mes", estado.inicio);
    else if (estado.inicio !== meses[0] || estado.fim !== meses.at(-1)) {
      q.set("inicio", estado.inicio); q.set("fim", estado.fim);
    }
    if (estado.codigo) q.set("municipio", estado.codigo);
    if (estado.comparar) q.set("comparar", estado.comparar);
    try { history.replaceState(null, "", location.pathname + (q.size ? "?" + q : "") + location.hash); }
    catch (_) { /* file:// pode impedir alterações de URL em alguns navegadores. */ }
  }

  function parar() {
    if (timer !== null) clearInterval(timer);
    timer = null;
    texto("reproduzir", "Reproduzir");
    $("reproduzir").setAttribute("aria-pressed", "false");
  }

  function escolher(inicio, fim = inicio, manual = true) {
    if (manual) parar();
    estado.inicio = inicio; estado.fim = fim; estado.evidencia = fim;
    render();
  }

  function territorio(c) {
    parar();
    if (mapa && estado.codigo !== c) $("mapa-atlas").setAttribute("viewBox", mapa.viewbox.join(" "));
    estado.codigo = c;
    if (estado.comparar === c) estado.comparar = "";
    render();
  }

  function espelhar() {
    $("municipio").value = estado.codigo;
    $("comparar").value = estado.comparar;
    $("inicio").value = estado.inicio; $("fim").value = estado.fim;
    $("mes").value = estado.inicio === estado.fim ? estado.inicio :
      estado.inicio === meses[0] && estado.fim === meses.at(-1) ? "" : "@intervalo";
    const i = meses.indexOf(estado.fim);
    $("tempo-mes").max = String(meses.length - 1); $("tempo-mes").value = String(i);
    texto("tempo-label", M.mesLegivel(estado.fim) + (estado.inicio !== estado.fim ? " · fim do recorte" : ""));
    $("mes-anterior").disabled = i <= 0;
    $("mes-seguinte").disabled = i >= meses.length - 1;
    $("evidencia-mes").value = estado.evidencia;
  }

  function metricas() {
    texto("met-total", M.numero(resumo.total));
    texto("met-dias", M.numero(resumo.dias));
    texto("dias-nota", resumo.dias === null ? "Matriz município × dia indisponível" : "Dias UTC com pelo menos um registro");
    texto("met-pico", resumo.pico ? M.numero(resumo.pico.n) : "—");
    texto("pico-nota", resumo.pico ? M.mesLegivel(resumo.pico.mes) : "Nenhum registro no recorte");
    texto("met-municipios", M.numero(resumo.numeroGrupos));
    texto("met-periodo", M.intervaloLegivel(estado.inicio, estado.fim));
    texto("estado", nome(estado.codigo) + " · " + M.intervaloLegivel(estado.inicio, estado.fim) +
      " · " + resumo.resultados.length + " meses publicados" + (resumo.lacunas ? " · " + resumo.lacunas + " meses indisponíveis" : ""));
    const anual = M.comparacaoAnual(catalogo, estado, resumo);
    texto("comparativo-ano", anual.motivo ?? (M.numero(anual.atual) + " contra " + M.numero(anual.anterior) +
      " em " + M.intervaloLegivel(anual.inicio, anual.fim) + (anual.percentual === null ?
        " · base anterior zero" : " · " + (anual.percentual > 0 ? "+" : "") + new Intl.NumberFormat("pt-BR", {maximumFractionDigits: 1}).format(anual.percentual) + "%") + " (registros, não risco)"));
    visivel("comparativo-municipio", !!estado.comparar);
    if (estado.comparar) texto("comparativo-municipio", nome(estado.comparar) + ": " +
      M.numero(M.soma(resumo.resultados.map(r => M.contagem(r, estado.comparar)))) + " detecções no mesmo recorte.");
    visivel("avisos-cobertura", !!resumo.avisos.length);
    if (resumo.avisos.length) texto("avisos-texto", "O INPE informou falhas de imageamento do Aqua em partes da América do Sul em " +
      resumo.avisos.map(d => d.split("-").reverse().join("/")).join(", ") + ". A extensão sobre o Amazonas não foi confirmada; não corrigimos nem estimamos contagens.");
  }

  function grafico() {
    const el = $("serie-mensal");
    el.replaceChildren();
    const largura = Math.max(720, slots.length * 42 + 68), altura = 238, base = 192, topo = 23, esquerda = 50;
    const passo = (largura - esquerda - 12) / slots.length;
    const max = Math.max(1, ...resultados.flatMap(r => [M.contagem(r, estado.codigo), estado.comparar ? M.contagem(r, estado.comparar) : 0]));
    el.setAttribute("viewBox", "0 0 " + largura + " " + altura);
    el.setAttribute("width", largura);
    el.classList.toggle("longa", slots.length > 16);
    texto("serie-principal", nome(estado.codigo)); texto("serie-comparacao", nome(estado.comparar));
    visivel("legenda-comparacao", !!estado.comparar);
    texto("grafico-contexto", "Série publicada · barras fora do recorte ficam atenuadas.");
    for (let i = 0; i <= 4; i++) {
      const valor = Math.round(max * i / 4), y = base - (base - topo) * valor / max;
      if (i > 0 && valor === Math.round(max * (i - 1) / 4)) continue;
      add(el, "line", {x1: esquerda, x2: largura - 8, y1: y, y2: y, class: "grade"});
      add(el, "text", {x: esquerda - 6, y: y + 4, "text-anchor": "end"}, M.numero(valor));
    }
    slots.forEach((slot, i) => {
      const x = esquerda + passo * i, dentro = !slot.lacuna && slot.mes >= estado.inicio && slot.mes <= estado.fim;
      if (slot.lacuna) {
        const r = add(el, "rect", {x: x + 4, y: topo, width: passo - 8, height: base - topo, class: "lacuna"});
        add(r, "title", {}, M.intervaloLegivel(slot.inicio, slot.fim) + " · dados indisponíveis");
        add(el, "text", {x: x + passo / 2, y: base + 17, "text-anchor": "middle"}, "…");
        return;
      }
      const n = M.contagem(slot.r, estado.codigo);
      const series = estado.comparar ? [n, M.contagem(slot.r, estado.comparar)] : [n];
      const w = (passo - 9) / series.length;
      series.forEach((v, j) => {
        const h = (base - topo) * v / max, bx = x + 4 + j * w;
        if (v) add(el, "rect", {x: bx, y: base - h, width: Math.max(1, w - 2), height: h, class: "barra-tempo" + (j ? " secundaria" : "") + (dentro ? "" : " fora")});
        else add(el, "line", {x1: bx, x2: bx + w - 2, y1: base, y2: base, class: "zero" + (dentro ? "" : " fora")});
      });
      if (resumo.avisos.some(d => d.startsWith(slot.mes))) add(el, "circle", {cx: x + passo / 2, cy: 12, r: 3, class: "aviso-mes"});
      add(el, "text", {x: x + passo / 2, y: base + 16, "text-anchor": "middle"}, M.mesLegivel(slot.mes).slice(0, 3));
      if (i === 0 || slot.mes.endsWith("-01") || slots[i - 1]?.lacuna)
        add(el, "text", {x: x + passo / 2, y: base + 32, "text-anchor": "middle"}, slot.mes.slice(0, 4));
      const desc = M.mesLegivel(slot.mes) + " · " + nome(estado.codigo) + ": " + M.numero(n) + (estado.comparar ? " · " + nome(estado.comparar) + ": " + M.numero(series[1]) : "");
      const alvo = add(el, "rect", {x, y: 3, width: passo, height: base + 33, class: "alvo-tempo", "data-mes": slot.mes, "aria-pressed": estado.inicio === slot.mes && estado.fim === slot.mes});
      add(alvo, "title", {}, desc);
      alvo.addEventListener("pointerenter", () => texto("grafico-leitura", desc));
      alvo.addEventListener("focus", () => texto("grafico-leitura", desc));
      acionavel(alvo, desc, () => { escolher(slot.mes); $("serie-mensal").querySelector('[data-mes="' + slot.mes + '"]')?.focus(); });
    });
    texto("grafico-leitura", M.intervaloLegivel(estado.inicio, estado.fim) + " · " + M.numero(resumo.total) + " detecções");
  }

  function diario() {
    const unico = estado.inicio === estado.fim;
    visivel("diario-box", unico); visivel("diario-placeholder", !unico);
    if (!unico) return;
    const r = resumo.resultados[0], el = $("serie-diaria");
    const valores = M.serieDiaria(r, estado.codigo);
    el.replaceChildren();
    el.setAttribute("aria-label", "Detalhe diário UTC · " + nome(estado.codigo) + " " + estado.codigo + " · " + M.mesLegivel(r.mes));
    texto("soma-serie", M.numero(resumo.total));
    texto("legenda-serie", nome(estado.codigo) + " · UTC · " + M.mesLegivel(r.mes));
    texto("diario-nota", valores === null ? "Matriz diária municipal indisponível; não imputamos zeros." : "Inspeção diária, não comparação de risco; cobertura observacional desconhecida.");
    if (valores === null) return;
    const max = Math.max(1, ...valores), base = 125, passo = 674 / valores.length;
    add(el, "line", {x1: 36, x2: 710, y1: base, y2: base, class: "grade"});
    add(el, "text", {x: 30, y: 20, "text-anchor": "end"}, M.numero(max));
    valores.forEach((n, i) => {
      const x = 36 + i * passo, h = n / max * 105;
      const bar = n ? add(el, "rect", {x, y: base - h, width: passo - 3, height: h, class: "barra-tempo"}) :
        add(el, "line", {x1: x, x2: x + passo - 3, y1: base, y2: base, class: "zero"});
      add(bar, "title", {}, r.dias[i][0] + " UTC: " + M.numero(n));
      if (i % 5 === 0 || i === valores.length - 1) add(el, "text", {x: x + passo / 2, y: base + 19, "text-anchor": "middle"}, String(i + 1));
    });
  }

  const limites = new Map(), simbolos = new Map();
  function prepararMapa() {
    if (!mapa || !mapa.municipios) return;
    const el = $("mapa-atlas");
    el.setAttribute("viewBox", mapa.viewbox.join(" "));
    visivel("mapa-canvas", true); visivel("mapa-indisponivel", false); visivel("mapa-legenda", true);
    $("mapa-reset").disabled = false;
    const camada = add(el, "g", {"aria-label": "Limites municipais"});
    for (const [c, g] of Object.entries(mapa.municipios)) {
      const p = add(camada, "path", {d: g.path, class: "limite", "fill-rule": "evenodd", "data-municipio": c});
      limites.set(c, p);
      acionavel(p, g.nome, () => territorio(c));
      p.addEventListener("pointerenter", () => detalheMapa(c));
      p.addEventListener("focus", () => detalheMapa(c));
    }
    const pontos = add(el, "g", {"aria-hidden": "true"});
    for (const [c, g] of Object.entries(mapa.municipios)) {
      simbolos.set(c, add(pontos, "circle", {cx: g.centro[0], cy: g.centro[1], r: 0, class: "simbolo"}));
    }
    const legenda = $("legenda-simbolos");
    [Math.max(1, Math.round(maxMapa / 10)), Math.max(1, Math.round(maxMapa / 2)), maxMapa].forEach((n, i) => {
      const r = raio(n) * .53, x = 26 + 50 * i;
      add(legenda, "circle", {cx: x, cy: 34 - r, r, fill: "#a65a37", "fill-opacity": ".72"});
      add(legenda, "text", {x, y: 49, "text-anchor": "middle", "font-size": 10, fill: "currentColor"}, M.numero(n));
    });
  }

  function detalheMapa(c) {
    texto("mapa-detalhe", nome(c) + " · " + M.numero(resumo.grupos.get(c) ?? 0) + " detecções no recorte");
  }

  function cartografia() {
    if (!mapa) return;
    texto("mapa-recorte", M.intervaloLegivel(estado.inicio, estado.fim) + " · município informado pelo INPE");
    for (const [c, p] of limites) {
      const n = resumo.grupos.get(c) ?? 0;
      p.classList.toggle("selecionado", c === estado.codigo);
      p.classList.toggle("comparado", c === estado.comparar);
      p.setAttribute("aria-pressed", String(c === estado.codigo));
      p.setAttribute("aria-label", nome(c) + ": " + M.numero(n) + " detecções");
      simbolos.get(c).setAttribute("r", raio(n));
    }
    const fora = M.soma([...resumo.grupos].filter(([c]) => !limites.has(c)).map(([, n]) => n));
    texto("mapa-nao-mapeados", fora ? M.numero(fora) + " detecções em grupos sem geometria municipal reconhecida." : "Todos os grupos com registros têm geometria municipal reconhecida.");
    $("mapa-selecao").disabled = !limites.has(estado.codigo);
    const link = $("link-mapa");
    if (link) {
      const q = new URLSearchParams({mes: estado.fim});
      if (limites.has(estado.codigo)) q.set("municipio", estado.codigo);
      link.href = "mapa.html?" + q;
      link.title = "Abre o diagnóstico espacial do último mês do recorte";
    }
    if (estado.codigo) detalheMapa(estado.codigo); else texto("mapa-detalhe", "Amazonas · " + M.numero(M.soma([...resumo.grupos.values()])) + " detecções no recorte");
  }

  function ranking() {
    const busca = $("busca-municipio").value;
    const {lista, total, temMais} = M.selecaoRanking(resumo.ranking, estado, busca, $("ordenar-ranking").value, expandido);
    const el = $("ranking"); el.replaceChildren();
    texto("ranking-count", resumo.ranking.filter(g => g.reconhecido).length + " municípios reconhecidos com registros · " + M.intervaloLegivel(estado.inicio, estado.fim));
    const max = Math.max(1, ...resumo.ranking.map(g => g.n));
    for (const g of lista) {
      const li = document.createElement("li");
      li.classList.toggle("ativa", g.codigo === estado.codigo); li.classList.toggle("comparado", g.codigo === estado.comparar);
      const pos = document.createElement("span"); pos.className = "ranking-pos"; pos.textContent = g.pos === null ? "—" : g.pos + ".";
      const b = document.createElement("button"); b.type = "button"; b.textContent = g.nome; b.dataset.codigo = g.codigo;
      b.setAttribute("aria-pressed", String(g.codigo === estado.codigo)); b.addEventListener("click", () => { territorio(g.codigo); $("ranking").querySelector('[data-codigo="' + g.codigo + '"]')?.focus(); });
      const valor = document.createElement("span"); valor.className = "ranking-valor"; valor.textContent = M.numero(g.n);
      const bar = svg("svg", {class: "barra-rank", viewBox: "0 0 100 4", preserveAspectRatio: "none", "aria-hidden": "true"});
      add(bar, "rect", {x: 0, y: 0, width: 100 * g.n / max, height: 4});
      li.append(pos, b, valor, bar); el.append(li);
    }
    if (!total) { const li = document.createElement("li"); li.className = "sem-dados"; li.textContent = "Nenhum grupo com registros para esta busca."; el.append(li); }
    $("ranking-expandir").hidden = !temMais && !expandido;
    texto("ranking-expandir", expandido ? "Mostrar menos" : "Ver todos");
    $("ranking-expandir").setAttribute("aria-expanded", String(expandido));
  }

  function evidencia() {
    const r = resultados.find(x => x.mes === estado.evidencia);
    texto("origem", r.sintetico ? "Amostra sintética · não observacional" : r.aquisicao ? "Coleta registrada · " + r.aquisicao.acesso_em_utc : "Entrada local · origem remota não comprovada");
    texto("hash-snapshot", r.snapshot_sha256);
    const esperado = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/mensal/Brasil/focos_mensal_br_" + r.mes.replace("-", "") + ".csv";
    const temFonte = !r.sintetico && r.aquisicao?.url === esperado && r.aquisicao.sha256 === r.snapshot_sha256;
    visivel("link-entrada", temFonte);
    if (temFonte) $("link-entrada").href = esperado;
    else $("link-entrada").removeAttribute("href");
    texto("id-recorte", r.recorte.satelite + " · " + M.mesLegivel(r.mes) + " · UTC");
    texto("hash-execucao", r.execucao_sha256);
    texto("evidencia-malha", mapa ? "IBGE " + mapa.edicao_malha + " · SHA-256 " + mapa.malha_sha256 : "Referência municipal IBGE · sem malha integrada");
    $("link-manifesto").href = caminho(r.execucao_sha256) + "manifesto.json";
    $("link-contexto").href = caminho(r.execucao_sha256) + "contexto.json";
  }

  function render() {
    resumo = M.resumo(catalogo, estado);
    espelhar(); metricas(); grafico(); diario(); cartografia(); ranking(); evidencia();
    document.querySelectorAll("#resultados tr").forEach(tr => { tr.hidden = tr.dataset.mes < estado.inicio || tr.dataset.mes > estado.fim; });
    atualizarURL();
  }

  controles.forEach(id => { $(id).disabled = false; });
  prepararMapa();
  $("municipio").addEventListener("change", e => territorio(e.target.value));
  $("comparar").addEventListener("change", e => { parar(); estado.comparar = e.target.value !== estado.codigo ? e.target.value : ""; render(); });
  $("mes").addEventListener("change", e => {
    if (e.target.value === "@intervalo") { $("intervalo").open = true; return; }
    if (e.target.value) escolher(e.target.value); else escolher(meses[0], meses.at(-1));
  });
  $("aplicar-intervalo").addEventListener("click", () => {
    const a = $("inicio").value, b = $("fim").value;
    texto("erro-intervalo", a > b ? "O início deve ser anterior ou igual ao fim." : "");
    if (a <= b) { escolher(a, b); $("intervalo").open = false; }
  });
  $("ultimos-tres").addEventListener("click", () => {
    const fim = meses.at(-1), inicio = meses.find(m => M.ordinal(m) >= M.ordinal(fim) - 2);
    escolher(inicio, fim); $("intervalo").open = false;
  });
  $("tempo-mes").addEventListener("input", e => escolher(meses[Number(e.target.value)]));
  $("mes-anterior").addEventListener("click", () => escolher(meses[meses.indexOf(estado.fim) - 1]));
  $("mes-seguinte").addEventListener("click", () => escolher(meses[meses.indexOf(estado.fim) + 1]));
  $("reproduzir").addEventListener("click", () => {
    if (timer !== null) { parar(); return; }
    if (estado.inicio !== estado.fim || estado.fim === meses.at(-1)) escolher(meses[0], meses[0], false);
    texto("reproduzir", "Pausar"); $("reproduzir").setAttribute("aria-pressed", "true");
    timer = setInterval(() => {
      const i = meses.indexOf(estado.fim) + 1;
      if (i >= meses.length) { parar(); return; }
      escolher(meses[i], meses[i], false);
      if (i === meses.length - 1) parar();
    }, 1500);
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden) parar(); });
  $("busca-municipio").addEventListener("input", ranking);
  $("ordenar-ranking").addEventListener("change", ranking);
  $("ranking-expandir").addEventListener("click", () => { expandido = !expandido; ranking(); });
  $("evidencia-mes").addEventListener("change", e => { estado.evidencia = e.target.value; evidencia(); });
  $("mapa-reset").addEventListener("click", () => { if (mapa) $("mapa-atlas").setAttribute("viewBox", mapa.viewbox.join(" ")); });
  $("mapa-selecao").addEventListener("click", () => {
    const b = mapa?.municipios[estado.codigo]?.bounds;
    if (!b) return;
    const w = Math.max(20, b[2] - b[0]), h = Math.max(20, b[3] - b[1]);
    $("mapa-atlas").setAttribute("viewBox", [b[0] - w * .18, b[1] - h * .18, w * 1.36, h * 1.36].join(" "));
  });
  render();
})();
