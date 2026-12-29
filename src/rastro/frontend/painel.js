"use strict";

(() => {
  const M = RastroModelo, C = RastroCartografia;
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
  const mesesEspaciais = (mapa?.periodos_espaciais ?? []).filter(p => p.diagnostico).map(p => p.mes);
  const espCatalogo = C.mapaDados(mapa?.periodos_espaciais, totCatalogo, mesesEspaciais, "espacial");
  const maxMapa = Math.max(1, ...totCatalogo.values(), ...espCatalogo.grupos.values());
  const raio = n => C.raioPx(n, maxMapa);
  let vista = mapa ? [...mapa.viewbox] : null, modoMapa = "inpe", modoNavegar = false;
  let previa = null, gruposMapa = null, sondado = "", leituraMira = null;
  let arraste = null, bloquearClique = false, framePonteiro = null;
  const rankingNos = new Map();
  const caminho = h => "resultados/" + h + "/";
  const controles = ["municipio", "mes", "inicio", "fim", "aplicar-intervalo", "ultimos-tres", "comparar", "busca-municipio", "ordenar-ranking", "ranking-expandir", "evidencia-mes", "tempo-mes", "reproduzir"];

  function atualizarURL() {
    const q = new URLSearchParams();
    if (estado.inicio === estado.fim) q.set("mes", estado.inicio);
    else if (estado.inicio !== meses[0] || estado.fim !== meses.at(-1)) {
      q.set("inicio", estado.inicio); q.set("fim", estado.fim);
    }
    if (janela !== 28) q.set("janela", String(janela));
    if (minimo !== 2) q.set("minimo", String(minimo));
    if (raioInvestigacao !== 1000) q.set("raio", String(raioInvestigacao));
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
      const prever = () => { texto("grafico-leitura", desc); preverMes(slot.r); };
      alvo.addEventListener("pointerenter", prever);
      alvo.addEventListener("focus", prever);
      alvo.addEventListener("pointerleave", () => encerrarPrevia(slot.mes));
      alvo.addEventListener("blur", () => encerrarPrevia(slot.mes));
      acionavel(alvo, desc, () => { escolher(slot.mes); $("serie-mensal").querySelector('[data-mes="' + slot.mes + '"]')?.focus(); });
    });
    texto("grafico-leitura", M.intervaloLegivel(estado.inicio, estado.fim) + " · " + M.numero(resumo.total) + " detecções");
  }

  let janela = 28, minimo = 2, celulas = null, picos = new Set();
  const decimal = new Intl.NumberFormat("pt-BR", {maximumFractionDigits:2});
  function sinais() {
    const t = RastroSinais.triagem(catalogo, estado, janela);
    picos = new Set(t.picos.map(d => d.data));
    visivel("sinais", true);
    const intervalo = M.intervaloLegivel(estado.inicio, estado.fim);
    texto("sinais-recorte", nome(estado.codigo) + " · " + intervalo + " · UTC");
    texto("sinais-resumo", t.avaliados
      ? M.numero(t.picos.length) + (t.picos.length === 1 ? " pico" : " picos") + " em " + M.numero(t.avaliados) + " dias avaliados de " + M.numero(t.dias.length) + " publicados."
      : "Sem dias avaliáveis neste recorte.");
    const causas = {historico:"histórico insuficiente", dados:"dados incompatíveis ou indisponíveis",
      aviso:"aviso de imageamento na data ou na referência", constante:"MAD igual a zero"};
    const motivos = Object.entries(t.motivos).filter(([,n]) => n).map(([chave,n]) => M.numero(n) + " por " + causas[chave]);
    texto("sinais-limites", (motivos.length ? "Dias sem escore — " + motivos.join(", ") + ". " : "") +
      (resumo.lacunas ? "Meses ausentes ficam fora da contagem. " : "") + "Triagem exploratória, sem ajuste sazonal.");
    const lista = $("picos-lista");
    lista.replaceChildren();
    visivel("picos-box", !!t.picos.length);
    for (const d of t.picos) {
      const tr = document.createElement("tr");
      const cab = document.createElement("th");
      cab.scope = "row"; cab.dataset.label = "Data UTC";
      const b = document.createElement("button");
      b.type = "button"; b.textContent = d.data.split("-").reverse().join("/");
      b.addEventListener("click", () => {
        escolher(d.data.slice(0,7));
        $("serie-diaria").focus();
      });
      cab.append(b); tr.append(cab);
      for (const [rotulo,n] of [["Registros",d.n],["Mediana",d.mediana],["MAD",d.mad],["Escore",d.z]]) {
        const td = document.createElement("td");
        td.dataset.label = rotulo; td.className = "num"; td.textContent = decimal.format(n);
        tr.append(td);
      }
      lista.append(tr);
    }
    texto("h3-recorte", "Amazonas · " + intervalo + " · resolução 6");
    celulas = RastroSinais.recorrencia(mapa, resumo, estado.codigo);
    mostrarGrade();
  }

  let raioInvestigacao = 1000, dadosDivergencias = null;
  const I = RastroInvestigacao;
  const rotulosExclusao = {historico:"histórico insuficiente", dados:"dados indisponíveis",
    aviso:"aviso de imageamento", constante:"MAD zero"};
  function celulaTexto(tr, label, value, cabecalho = false) {
    const td = document.createElement(cabecalho ? "th" : "td");
    if (cabecalho) td.scope = "row";
    td.dataset.label = label; td.textContent = value; tr.append(td);
    return td;
  }

  function sensibilidade() {
    const s = I.sensibilidade(catalogo, estado);
    const w = I.semanas(catalogo,estado);
    texto("semanas-resumo",M.numero(w.completas.length)+" semanas completas · "+
      M.numero(w.completas.filter(x=>x.avisos).length)+" com aviso · "+
      M.numero(w.parciais+w.invalidas)+" semanas com dados parciais ou incompatíveis excluídas."+
      (resumo.lacunas?" Semanas inteiramente ausentes também ficam fora.":""));
    visivel("semanas-box",w.completas.length>0);
    $("semanas-lista").replaceChildren();
    for (const v of [...w.completas].reverse()) {
      const tr = document.createElement("tr");
      celulaTexto(tr,"Semana UTC",v.inicio.split("-").reverse().join("/")+" a "+v.fim.split("-").reverse().join("/"),true);
      celulaTexto(tr,"Registros",M.numero(v.n));
      celulaTexto(tr,"Avisos",v.avisos?M.numero(v.avisos)+" dia(s)":"Nenhum listado");
      $("semanas-lista").append(tr);
    }
    texto("sensibilidade-recorte", nome(estado.codigo) + " · " + M.intervaloLegivel(estado.inicio, estado.fim));
    texto("sensibilidade-resumo", M.numero(s.candidatos.length) + " dias destacados em pelo menos uma janela");
    texto("sensibilidade-todas", M.numero(s.emTodas));
    texto("sensibilidade-variaveis", M.numero(s.variaveis));
    texto("sensibilidade-incompletas", M.numero(s.incompletos));
    texto("sensibilidade-nota", M.numero(s.avaliadosEmTodas) + " de " + M.numero(s.dias) +
      " dias publicados puderam ser avaliados nas três referências." + (resumo.lacunas ? " Meses ausentes não foram imputados." : ""));
    visivel("sensibilidade-box", s.candidatos.length > 0);
    const lista = $("sensibilidade-lista");
    lista.replaceChildren();
    for (const d of s.candidatos) {
      const tr = document.createElement("tr"), th = celulaTexto(tr,"Data UTC","",true);
      const b = document.createElement("button");
      b.type = "button"; b.textContent = d.data.split("-").reverse().join("/");
      b.addEventListener("click", () => {
        const atual = I.JANELAS.indexOf(janela);
        if (!d.valores[atual]?.pico) janela = I.JANELAS[d.valores.findIndex(v=>v.pico)];
        $("janela-sinais").value = String(janela);
        escolher(d.data.slice(0,7));
        $("serie-diaria").focus();
      });
      th.append(b);
      celulaTexto(tr,"Registros",M.numero(d.n));
      d.valores.forEach((v,i) => {
        const td = celulaTexto(tr,I.JANELAS[i]+" dias",v.motivo
          ? "Sem escore (" + rotulosExclusao[v.motivo] + ")" : decimal.format(v.z)+(v.pico?" · pico":""));
        if (v.pico) td.className = "escore-pico";
      });
      lista.append(tr);
    }
  }

  function mostrarDistancias() {
    const d = dadosDivergencias?.distancias?.find(v=>v.raio===raioInvestigacao);
    visivel("divergencias-distancias", !!d);
    if (!d) return;
    const total = d.ate+d.acima;
    $("divergencias-ate").setAttribute("max", String(total || 1));
    $("divergencias-ate").setAttribute("value", String(d.ate));
    visivel("divergencias-ate",total>0);
    texto("divergencias-raio", M.numero(d.ate)+" até "+M.numero(d.raio)+" m · "+M.numero(d.acima)+
      " acima · "+M.numero(total)+" divergências."+(total?"":" Sem divergências no período."));
  }

  function divergencias() {
    const d = dadosDivergencias = I.espacial(catalogo, mapa, resumo, estado.codigo);
    texto("divergencias-recorte", nome(estado.codigo) + " · " + M.intervaloLegivel(estado.inicio, estado.fim));
    visivel("divergencias-dados", !d.motivo);
    $("pares-lista").replaceChildren();
    if (d.motivo) { texto("divergencias-resumo",d.motivo); mostrarDistancias(); return; }
    texto("divergencias-resumo", estado.codigo
      ? M.numero(d.saidas)+" saída(s) da classificação INPE · "+M.numero(d.entradas)+" entrada(s) na malha"
      : M.numero(d.divergencias)+" divergências · "+M.numero(d.correspondencias)+" correspondências");
    texto("divergencias-nota", estado.codigo
      ? "Pares que envolvem o município selecionado. As distâncias agregadas estão disponíveis apenas para o estado."
      : M.numero(d.naoComparaveis)+" registro(s) sem comparação territorial válida (fora da malha, fronteira, conflito ou origem ausente/não reconhecida). Distâncias publicadas em "+d.comDistancias+
        " de "+d.meses+" meses."+(d.distancias?"":" A comparação por raio exige o período completo."));
    visivel("pares-box",d.pares.length>0);
    for (const p of d.pares) {
      const tr = document.createElement("tr");
      celulaTexto(tr,"INPE",nome(p.a),true);
      celulaTexto(tr,"Malha IBGE",nome(p.b));
      celulaTexto(tr,"Registros",M.numero(p.n));
      $("pares-lista").append(tr);
    }
    mostrarDistancias();
  }

  function mostrarGrade() {
    visivel("h3-filtro", !celulas.motivo);
    visivel("h3-visual", !celulas.motivo);
    const el = $("h3-mapa"), lista = $("h3-lista");
    el.replaceChildren(); lista.replaceChildren();
    if (celulas.motivo) { texto("h3-resumo", celulas.motivo); return; }
    const itens = celulas.repetidas.filter(c => c.meses.length >= minimo);
    const frase = M.numero(itens.length) + " de " + M.numero(celulas.ocupadas) +
      " células ocupadas têm registros em pelo menos " + minimo + " meses.";
    texto("h3-resumo", minimo > resumo.resultados.length ? "O mínimo escolhido supera o número de meses do recorte." : frase);
    visivel("h3-visual", itens.length > 0);
    if (!itens.length) return;
    el.setAttribute("viewBox", mapa.viewbox.join(" "));
    el.setAttribute("aria-label", frase + " Cada ponto representa uma célula.");
    add(el, "path", {class:"fundo", "fill-rule":"evenodd", d:Object.values(mapa.municipios).map(g => g.path).join(" ")});
    // Um caminho por conjunto evita milhares de nós no DOM.
    const marcas = itens.map(({centro:[x,y]}) => "M" + x + "," + y + "m-3,0a3,3 0 1,0 6,0a3,3 0 1,0 -6,0Z");
    add(el, "path", {class:"pontos",d:marcas.join("")});
    texto("h3-legenda", "Cada ponto representa uma célula com registros em meses distintos. Pontos próximos podem se sobrepor. " +
      (resumo.avisos.length ? "O período inclui avisos de imageamento." : ""));
    for (const c of itens.slice(0,8)) {
      const li = document.createElement("li");
      li.textContent = c.id + " · " + c.meses.length + " meses · " + M.numero(c.total) +
        " detecções · " + c.meses.map(M.mesLegivel).join(", ");
      lista.append(li);
    }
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
    if (picos.size) texto("diario-nota", "Barras em terracota indicam picos na janela de " + janela + " dias. Cobertura observacional desconhecida.");
    const max = Math.max(1, ...valores), base = 125, passo = 674 / valores.length;
    add(el, "line", {x1: 36, x2: 710, y1: base, y2: base, class: "grade"});
    add(el, "text", {x: 30, y: 20, "text-anchor": "end"}, M.numero(max));
    valores.forEach((n, i) => {
      const x = 36 + i * passo, h = n / max * 105;
      const bar = n ? add(el, "rect", {x, y: base - h, width: passo - 3, height: h, class: picos.has(r.dias[i][0]) ? "barra-tempo dia-pico" : "barra-tempo"}) :
        add(el, "line", {x1: x, x2: x + passo - 3, y1: base, y2: base, class: "zero"});
      add(bar, "title", {}, r.dias[i][0] + " UTC: " + M.numero(n));
      if (i % 5 === 0 || i === valores.length - 1) add(el, "text", {x: x + passo / 2, y: base + 19, "text-anchor": "middle"}, String(i + 1));
    });
  }

  const limites = new Map(), simbolos = new Map();
  let mira = null, linhaH = null, linhaV = null;
  const deltaClasses = ["neg1", "neg2", "neg3", "neutra", "pos1", "pos2", "pos3"];
  const sinal = n => (n > 0 ? "+" : "") + M.numero(n);

  function prepararMapa() {
    if (!mapa || !mapa.municipios) return;
    const el = $("mapa-atlas");
    el.setAttribute("viewBox", vista.join(" "));
    for (const id of ["mapa-canvas", "mapa-legenda", "mapa-ferramentas", "mapa-telemetria"]) visivel(id, true);
    visivel("mapa-indisponivel", false);
    for (const id of ["mapa-reset", "mapa-mais", "mapa-menos", "mapa-modo", "mapa-navegar"]) $(id).disabled = false;
    const camada = add(el, "g", {"aria-label": "Limites municipais"});
    for (const [c, g] of Object.entries(mapa.municipios)) {
      const p = add(camada, "path", {d: g.path, class: "limite", "fill-rule": "evenodd", "data-municipio": c});
      limites.set(c, p);
      acionavel(p, g.nome, () => territorio(c));
      p.addEventListener("pointerenter", () => destaque(c));
      p.addEventListener("pointerleave", () => { if (sondado === c) destaque(""); });
      p.addEventListener("focus", () => { destaque(c); mostrarMira(g.centro); });
      p.addEventListener("blur", () => { if (sondado === c) destaque(""); limparMira(); });
    }
    const pontos = add(el, "g", {"aria-hidden": "true"});
    for (const [c, g] of Object.entries(mapa.municipios)) {
      simbolos.set(c, add(pontos, "circle", {cx: g.centro[0], cy: g.centro[1], r: 0, class: "simbolo"}));
    }
    mira = add(el, "g", {class: "mira", "aria-hidden": "true", visibility: "hidden"});
    linhaH = add(mira, "line", {x1: -8, x2: 8, y1: 0, y2: 0});
    linhaV = add(mira, "line", {x1: 0, x2: 0, y1: -8, y2: 8});
    const legenda = $("legenda-simbolos");
    [Math.max(1, Math.round(maxMapa / 10)), Math.max(1, Math.round(maxMapa / 2)), maxMapa].forEach((n, i) => {
      const r = raio(n), x = 26 + 50 * i;
      add(legenda, "circle", {cx: x, cy: 45 - r, r, fill: "#a65a37", "fill-opacity": ".72", stroke: "#743d2a", "stroke-width": .5});
      add(legenda, "text", {x, y: 58, "text-anchor": "middle", "font-size": 10, fill: "currentColor"}, M.numero(n));
    });
    texto("mapa-coordenadas-nota", mapa.origem_projetada ? "E/N projetadas · EPSG:5880; não latitude/longitude" : "Distâncias relativas ao canto inferior esquerdo do mapa; origem absoluta não registrada");
    el.addEventListener("pointermove", moverPonteiro);
    el.addEventListener("pointerleave", e => {
      if (arraste && !arraste.movido) finalizarArraste(e);
      if (!arraste) limparMira();
    });
    el.addEventListener("pointerdown", e => {
      bloquearClique = false;
      if (!modoNavegar || !e.isPrimary || e.button !== 0) return;
      arraste = {id: e.pointerId, x: e.clientX, y: e.clientY, vista: [...vista], movido: false};
      limparMira();
    });
    el.addEventListener("pointerup", finalizarArraste);
    el.addEventListener("pointercancel", finalizarArraste);
    el.addEventListener("lostpointercapture", e => { if (arraste?.id === e.pointerId) finalizarArraste(e); });
    el.addEventListener("click", e => { if (bloquearClique) { e.preventDefault(); e.stopImmediatePropagation(); bloquearClique = false; } }, true);
    el.addEventListener("keydown", e => {
      if (e.target !== el) return;
      const delta = vista[2] * .12;
      const movimentos = {ArrowLeft: [-delta, 0], ArrowRight: [delta, 0], ArrowUp: [0, -delta], ArrowDown: [0, delta]};
      if (movimentos[e.key]) { e.preventDefault(); aplicarVista(C.mover(mapa.viewbox, vista, ...movimentos[e.key])); }
      else if (["+", "=", "-", "Home"].includes(e.key)) {
        e.preventDefault(); aplicarVista(e.key === "Home" ? [...mapa.viewbox] : C.zoom(mapa.viewbox, vista, e.key === "-" ? 1 / 1.5 : 1.5));
      }
    });
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => atualizarEscala()).observe(el);
  }

  function finalizarArraste(e) {
    if (arraste?.id !== e.pointerId) return;
    bloquearClique = arraste.movido;
    arraste = null;
    const el = $("mapa-atlas");
    if (el.hasPointerCapture?.(e.pointerId)) el.releasePointerCapture(e.pointerId);
    limparMira();
  }

  function moverPonteiro(e) {
    if (e.pointerType === "touch" && !arraste) return;
    const el = $("mapa-atlas"), rect = el.getBoundingClientRect();
    if (arraste?.id === e.pointerId) {
      const dx = e.clientX - arraste.x, dy = e.clientY - arraste.y;
      if (!arraste.movido && Math.hypot(dx, dy) > 5) {
        arraste.movido = true;
        el.setPointerCapture?.(e.pointerId);
      }
      if (arraste.movido) {
        const a = C.ajuste(arraste.vista, rect);
        if (a) aplicarVista(C.mover(mapa.viewbox, arraste.vista, -dx / a.k, -dy / a.k));
      }
      return;
    }
    if (framePonteiro !== null) cancelAnimationFrame(framePonteiro);
    const ponto = C.ponto(vista, rect, e.clientX, e.clientY);
    framePonteiro = requestAnimationFrame(() => {
      framePonteiro = null;
      if (ponto) mostrarMira(ponto); else limparMira();
    });
  }

  function limparMira() {
    if (framePonteiro !== null) { cancelAnimationFrame(framePonteiro); framePonteiro = null; }
    leituraMira = null;
    mira?.setAttribute("visibility", "hidden");
    texto("mapa-coordenadas", "Mova o ponteiro ou foque um território");
  }

  function mostrarMira(ponto) {
    if (!mapa || !mira) return;
    leituraMira = ponto;
    const coords = C.coordenadas(mapa, ponto);
    const a = C.ajuste(vista, $("mapa-atlas").getBoundingClientRect());
    if (a && coords) {
      const r = 8 / a.k;
      linhaH.setAttribute("x1", -r); linhaH.setAttribute("x2", r);
      linhaV.setAttribute("y1", -r); linhaV.setAttribute("y2", r);
      mira.setAttribute("transform", "translate(" + ponto.join(" ") + ")");
      mira.setAttribute("visibility", "visible");
      // Geometria simplificada (750 m), portanto não exibir falsa precisão de metros.
      const fmt = n => M.numero(Math.round(n / 1000)) + " km";
      texto("mapa-coordenadas", (coords.absoluto ? "E " : "X rel. ") + fmt(coords.x) + " · " + (coords.absoluto ? "N " : "Y rel. ") + fmt(coords.y));
    }
  }

  function atualizarEscala() {
    if (!mapa || !vista) return;
    const a = C.ajuste(vista, $("mapa-atlas").getBoundingClientRect());
    if (!a) return;
    const esc = C.escala(mapa.escala_m_por_unidade, a.k);
    const el = $("escala-metrica");
    el.replaceChildren();
    if (esc) {
      const rotulo = esc.metros >= 1000 ? M.numero(esc.metros / 1000) + " km" : M.numero(esc.metros) + " m";
      const x2 = 8 + esc.px;
      add(el, "path", {d: "M8 8V15H" + x2 + "V8", stroke: "currentColor", fill: "none", "stroke-width": 2});
      add(el, "text", {x: 8, y: 27, "font-size": 11, fill: "currentColor"}, rotulo);
      el.setAttribute("aria-label", "Escala projetada: " + rotulo);
    }
    if (gruposMapa) atualizarSimbolos(a.k);
    if (leituraMira) mostrarMira(leituraMira);
  }

  function aplicarVista(nova) {
    if (!mapa) return;
    vista = nova;
    $("mapa-atlas").setAttribute("viewBox", vista.join(" "));
    $("mapa-mais").disabled = mapa.viewbox[2] / vista[2] >= C.MAX_ZOOM - .001;
    $("mapa-menos").disabled = vista[2] >= mapa.viewbox[2] - .001;
    limparMira();
    atualizarEscala();
  }

  function atualizarSimbolos(k) {
    if (!gruposMapa || !Number.isFinite(k) || k <= 0) return;
    for (const [c, el] of simbolos) {
      const n = gruposMapa.grupos.get(c) ?? 0;
      el.setAttribute("r", gruposMapa.completo && modoMapa !== "diferenca" ? raio(n) / k : 0);
    }
  }

  function destaque(c) {
    if (sondado) {
      limites.get(sondado)?.classList.toggle("sondagem", false);
      rankingNos.get(sondado)?.classList.toggle("sondagem", false);
    }
    sondado = limites.has(c) ? c : "";
    if (sondado) {
      limites.get(sondado).classList.toggle("sondagem", true);
      rankingNos.get(sondado)?.classList.toggle("sondagem", true);
    }
    detalheMapa(sondado || estado.codigo);
  }

  function detalheMapa(c) {
    if (!gruposMapa || !mapa) return;
    if (!gruposMapa.completo) { texto("mapa-detalhe", "Diagnóstico espacial indisponível para parte do período; nenhuma contagem espacial foi estimada."); return; }
    const gInpe = previa ? previa.grupos : resumo.grupos;
    if (c) {
      const informado = gInpe.get(c) ?? 0;
      if (modoMapa === "inpe") texto("mapa-detalhe", nome(c) + " · " + M.numero(informado) + " detecções informadas");
      else if (!limites.has(c)) texto("mapa-detalhe", nome(c) + " · grupo sem geometria reconhecida");
      else {
        const espacial = gruposMapa.espaciais.get(c) ?? 0;
        texto("mapa-detalhe", nome(c) + " · INPE " + M.numero(informado) + " · IBGE espacial " + M.numero(espacial) + " · Δ " + sinal(espacial - informado));
      }
    } else {
      const total = M.soma([...gInpe.values()]);
      texto("mapa-detalhe", modoMapa === "inpe" ? "Amazonas · " + M.numero(total) + " detecções informadas" :
        "Amazonas · " + M.numero(total - gruposMapa.semAtribuicao) + " atribuídas espacialmente de " + M.numero(total));
    }
  }

  function preverMes(r) {
    if (!mapa || !resumo || (estado.inicio === r.mes && estado.fim === r.mes)) return;
    previa = {mes: r.mes, grupos: M.gruposPeriodo([r])};
    cartografia();
  }

  function encerrarPrevia(mes) {
    if (!previa || previa.mes !== mes) return;
    previa = null;
    cartografia();
    texto("grafico-leitura", M.intervaloLegivel(estado.inicio, estado.fim) + " · " + M.numero(resumo.total) + " detecções");
  }

  function cartografia() {
    if (!mapa) return;
    const grupos = previa ? previa.grupos : resumo.grupos;
    const recorteMeses = previa ? [previa.mes] : resumo.resultados.map(r => r.mes);
    const quantidadeEsperada = previa ? 1 : resumo.esperados;
    gruposMapa = C.mapaDados(mapa.periodos_espaciais, grupos, recorteMeses, modoMapa, quantidadeEsperada);
    const leg = modoMapa === "inpe" ? "município informado pelo INPE" : modoMapa === "espacial" ? "atribuição espacial pela malha IBGE" : "diferença espacial − informada";
    texto("mapa-recorte", (previa ? M.mesLegivel(previa.mes) + " · prévia" : M.intervaloLegivel(estado.inicio, estado.fim)) + " · " + leg);
    visivel("mapa-previa", !!previa);
    if (previa) texto("mapa-previa", "Prévia · " + M.mesLegivel(previa.mes) + " · filtros mantidos");
    visivel("mapa-legenda", modoMapa !== "diferenca" && gruposMapa.completo);
    visivel("delta-legenda", modoMapa === "diferenca" && gruposMapa.completo);
    for (const [c, p] of limites) {
      const n = gruposMapa.grupos.get(c) ?? 0;
      p.classList.toggle("selecionado", c === estado.codigo);
      p.classList.toggle("comparado", c === estado.comparar);
      p.classList.toggle("sem-diagnostico", !gruposMapa.completo);
      for (const classe of deltaClasses) p.classList.toggle(classe, gruposMapa.completo && modoMapa === "diferenca" && classe === C.classeDiferenca(n));
      p.setAttribute("aria-pressed", String(c === estado.codigo));
      p.setAttribute("aria-label", nome(c) + ": " + (!gruposMapa.completo ? "diagnóstico indisponível" : modoMapa === "diferenca" ? "diferença " + sinal(n) : M.numero(n) + " detecções"));
    }
    if (modoMapa === "inpe") {
      const fora = M.soma([...grupos].filter(([c]) => !limites.has(c)).map(([, n]) => n));
      texto("mapa-nao-mapeados", fora ? M.numero(fora) + " detecções em grupos sem geometria municipal reconhecida." : "Todos os grupos com registros têm geometria municipal reconhecida.");
    } else texto("mapa-nao-mapeados", gruposMapa.completo ? M.numero(gruposMapa.semAtribuicao) + (gruposMapa.semAtribuicao === 1 ? " detecção sem atribuição espacial única, fora do mapa." : " detecções sem atribuição espacial única, fora do mapa.") : "Sem dados espaciais completos neste recorte.");
    visivel("mapa-diagnostico", modoMapa !== "inpe");
    if (modoMapa !== "inpe") texto("mapa-diagnostico", gruposMapa.diagnosticos + " de " + quantidadeEsperada + " meses do intervalo com diagnóstico." +
      (gruposMapa.completo ? " " + M.numero(gruposMapa.divergencias) + " divergências individuais; o saldo municipal não equivale à sua quantidade." : " Não imputamos zeros para meses sem diagnóstico."));
    $("mapa-selecao").disabled = !limites.has(estado.codigo);
    const link = $("link-mapa");
    if (link) {
      const q = new URLSearchParams({mes: estado.fim});
      if (limites.has(estado.codigo)) q.set("municipio", estado.codigo);
      link.href = "mapa.html?" + q;
      link.title = "Abre o diagnóstico espacial do último mês do recorte";
    }
    detalheMapa(sondado || estado.codigo);
    atualizarEscala();
  }

  function ranking() {
    const busca = $("busca-municipio").value;
    const {lista, total, temMais} = M.selecaoRanking(resumo.ranking, estado, busca, $("ordenar-ranking").value, expandido);
    const el = $("ranking"); el.replaceChildren(); rankingNos.clear();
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
      rankingNos.set(g.codigo, li);
      li.classList.toggle("sondagem", g.codigo === sondado);
      if (limites.has(g.codigo)) {
        li.addEventListener("pointerenter", () => destaque(g.codigo));
        li.addEventListener("pointerleave", () => { if (sondado === g.codigo) destaque(""); });
        b.addEventListener("focus", () => destaque(g.codigo));
        b.addEventListener("blur", () => { if (sondado === g.codigo) destaque(""); });
      }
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
    previa = null;
    resumo = M.resumo(catalogo, estado);
    espelhar(); metricas(); grafico(); sinais(); sensibilidade(); divergencias(); diario(); cartografia(); ranking(); evidencia();
    document.querySelectorAll("#resultados tr").forEach(tr => { tr.hidden = tr.dataset.mes < estado.inicio || tr.dataset.mes > estado.fim; });
    atualizarURL();
  }

  controles.forEach(id => { $(id).disabled = false; });
  visivel("link-sinais", true);
  visivel("investigacao-avancada", true);
  $("raio-investigacao").addEventListener("change", e => {
    parar(); raioInvestigacao = Number(e.target.value); mostrarDistancias(); atualizarURL();
  });
  $("janela-sinais").addEventListener("change", e => {
    parar(); janela = Number(e.target.value); sinais(); diario(); atualizarURL();
  });
  $("minimo-h3").addEventListener("change", e => {
    parar(); minimo = Number(e.target.value); mostrarGrade(); atualizarURL();
  });
  const opcoes = new URLSearchParams(location.search);
  if (["14","42"].includes(opcoes.get("janela"))) janela = Number(opcoes.get("janela"));
  if (["3","5"].includes(opcoes.get("minimo"))) minimo = Number(opcoes.get("minimo"));
  $("janela-sinais").value = String(janela);
  $("minimo-h3").value = String(minimo);
  if (I.RAIOS.map(String).includes(opcoes.get("raio"))) raioInvestigacao = Number(opcoes.get("raio"));
  $("raio-investigacao").value = String(raioInvestigacao);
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
  $("mapa-reset").addEventListener("click", () => { if (mapa) aplicarVista([...mapa.viewbox]); });
  $("mapa-mais").addEventListener("click", () => { if (mapa) aplicarVista(C.zoom(mapa.viewbox, vista, 1.5)); });
  $("mapa-menos").addEventListener("click", () => { if (mapa) aplicarVista(C.zoom(mapa.viewbox, vista, 1 / 1.5)); });
  $("mapa-selecao").addEventListener("click", () => {
    const b = mapa?.municipios[estado.codigo]?.bounds;
    if (b) aplicarVista(C.enquadrar(mapa.viewbox, b));
  });
  $("mapa-modo").addEventListener("change", e => {
    modoMapa = ["inpe", "espacial", "diferenca"].includes(e.target.value) ? e.target.value : "inpe";
    cartografia();
  });
  $("mapa-navegar").addEventListener("click", () => {
    modoNavegar = !modoNavegar;
    $("mapa-canvas").classList.toggle("navegando", modoNavegar);
    $("mapa-navegar").setAttribute("aria-pressed", String(modoNavegar));
    texto("mapa-navegar", modoNavegar ? "Parar de mover" : "Mover mapa");
  });
  render();
  if (mapa) aplicarVista([...mapa.viewbox]);
})();
