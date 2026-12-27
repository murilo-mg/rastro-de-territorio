"use strict";

// Modelo de consulta puro: sem DOM, rede ou alteração dos objetos do catálogo.
const RastroModelo = (() => {
  const SEM_CODIGO = "@sem_codigo";
  const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  const AVISOS_AQUA = Object.freeze(["2026-07-10", "2026-07-22", "2026-08-12"]);
  const formato = new Intl.NumberFormat("pt-BR");
  const colator = new Intl.Collator("pt-BR");
  const chave = codigo => codigo ?? SEM_CODIGO;
  const soma = valores => valores.reduce((s, v) => s + v, 0);
  const numero = n => n == null ? "—" : formato.format(n);
  const mesLegivel = m => MESES[Number(m.slice(5, 7)) - 1] + "/" + m.slice(0, 4);
  const ordinal = mes => Number(mes.slice(0, 4)) * 12 + Number(mes.slice(5, 7)) - 1;
  const deOrdinal = n => String(Math.floor(n / 12)).padStart(4, "0") + "-" + String(n % 12 + 1).padStart(2, "0");
  const intervaloLegivel = (inicio, fim) => inicio === fim ? mesLegivel(inicio) : mesLegivel(inicio) + " a " + mesLegivel(fim);

  function nomes(catalogo) {
    const resultado = new Map(catalogo.referencia_municipal.map(m => [m.municipio_id, m.nome]));
    for (const r of catalogo.resultados) {
      for (const g of r.municipios) {
        const c = chave(g.codigo);
        if (!resultado.has(c)) resultado.set(c, c === SEM_CODIGO ? "Sem código" : "Código não reconhecido · " + c);
      }
    }
    resultado.set(SEM_CODIGO, "Sem código");
    return resultado;
  }

  function contagem(r, codigo) {
    return codigo ? (r.municipios.find(g => chave(g.codigo) === codigo)?.deteccoes ?? 0) : r.deteccoes;
  }

  function serieDiaria(r, codigo) {
    if (!codigo) return r.dias.map(d => d[1]);
    if (contagem(r, codigo) === 0) return r.dias.map(() => 0);
    // Ausência de matriz para um grupo com registros não é ausência de detecções.
    const pontos = r.municipios_diarios?.find(g => chave(g.codigo) === codigo)?.valores;
    return r.matriz_disponivel === true && Array.isArray(pontos) && pontos.length === r.dias.length
      ? pontos : null;
  }

  function diasComDeteccao(resultados, codigo) {
    const series = resultados.map(r => serieDiaria(r, codigo));
    return series.some(v => v === null) ? null : soma(series.map(v => v.filter(n => n > 0).length));
  }

  function filtrar(resultados, inicio, fim) {
    return resultados.filter(r => r.mes >= inicio && r.mes <= fim);
  }

  function estadoInicial(catalogo, query) {
    const resultados = catalogo.resultados;
    const meses = new Set(resultados.map(r => r.mes));
    const disponiveis = nomes(catalogo);
    const unico = query.get("mes");
    let inicio = resultados[0].mes, fim = resultados.at(-1).mes;
    if (meses.has(unico)) {
      inicio = fim = unico;
    } else if (meses.has(query.get("inicio")) && meses.has(query.get("fim")) && query.get("inicio") <= query.get("fim")) {
      inicio = query.get("inicio");
      fim = query.get("fim");
    }
    const codigo = disponiveis.has(query.get("municipio")) ? query.get("municipio") : "";
    const comparar = disponiveis.has(query.get("comparar")) && query.get("comparar") !== codigo ? query.get("comparar") : "";
    return {inicio, fim, codigo, comparar, evidencia: fim};
  }

  function gruposPeriodo(resultados) {
    const grupos = new Map();
    for (const r of resultados) {
      for (const g of r.municipios) {
        const c = chave(g.codigo);
        grupos.set(c, (grupos.get(c) || 0) + g.deteccoes);
      }
    }
    return grupos;
  }

  function ranking(catalogo, resultados) {
    const labels = nomes(catalogo);
    const reconhecidos = new Set(catalogo.referencia_municipal.map(m => m.municipio_id));
    const grupos = [...gruposPeriodo(resultados)].filter(([, n]) => n > 0).map(([codigo, n]) => ({
      codigo, n, nome: labels.get(codigo) ?? codigo, reconhecido: reconhecidos.has(codigo),
    }));
    grupos.sort((a, b) => Number(b.reconhecido) - Number(a.reconhecido) || b.n - a.n ||
      colator.compare(a.nome, b.nome) || colator.compare(a.codigo, b.codigo));
    let posicao = 0;
    return grupos.map(g => ({...g, pos: g.reconhecido ? ++posicao : null}));
  }

  function resumo(catalogo, estado) {
    const resultados = filtrar(catalogo.resultados, estado.inicio, estado.fim);
    const grupos = gruposPeriodo(resultados);
    const esperado = ordinal(estado.fim) - ordinal(estado.inicio) + 1;
    const serie = resultados.map(r => ({mes: r.mes, n: contagem(r, estado.codigo)}));
    const pico = serie.reduce((melhor, v) => melhor === null || v.n > melhor.n ? v : melhor, null);
    return {
      resultados, grupos,
      total: soma(serie.map(v => v.n)),
      dias: diasComDeteccao(resultados, estado.codigo),
      pico: pico?.n > 0 ? pico : null,
      numeroGrupos: [...grupos].filter(([c, n]) => n > 0 && (!estado.codigo || c === estado.codigo)).length,
      esperados: esperado,
      lacunas: esperado - resultados.length,
      ranking: ranking(catalogo, resultados),
      avisos: resultados.some(r => r.recorte.satelite === "AQUA_M-T" && !r.sintetico)
        ? AVISOS_AQUA.filter(d => d.slice(0, 7) >= estado.inicio && d.slice(0, 7) <= estado.fim) : [],
    };
  }

  function comparacaoAnual(catalogo, estado, atual) {
    if (atual.lacunas) return {motivo: "O recorte contém meses indisponíveis."};
    const inicio = deOrdinal(ordinal(estado.inicio) - 12);
    const fim = deOrdinal(ordinal(estado.fim) - 12);
    const anteriores = filtrar(catalogo.resultados, inicio, fim);
    if (anteriores.length !== atual.esperados) return {motivo: "Não há o intervalo equivalente completo no ano anterior."};
    if (atual.resultados.some((r, i) => r.sintetico || anteriores[i].sintetico ||
      r.recorte.satelite !== anteriores[i].recorte.satelite || r.recorte.estado_id !== anteriores[i].recorte.estado_id ||
      r.recorte.fuso_agregacao !== anteriores[i].recorte.fuso_agregacao)) {
      return {motivo: "Séries com fonte sintética ou recortes incompatíveis."};
    }
    const anterior = soma(anteriores.map(r => contagem(r, estado.codigo)));
    return {inicio, fim, anterior, atual: atual.total, diferenca: atual.total - anterior,
      percentual: anterior > 0 ? (atual.total - anterior) / anterior * 100 : null};
  }

  // Lacunas pequenas e grandes têm o mesmo tratamento: marca de intervalo,
  // nunca zeros imputados nem alocação da série inteira de décadas vazias.
  function linhaTempo(catalogo) {
    const slots = [];
    for (const r of catalogo.resultados) {
      const anterior = slots.at(-1);
      if (anterior && ordinal(r.mes) - ordinal(anterior.mes) > 1) {
        slots.push({
          lacuna: true, inicio: deOrdinal(ordinal(anterior.mes) + 1),
          fim: deOrdinal(ordinal(r.mes) - 1), quantidade: ordinal(r.mes) - ordinal(anterior.mes) - 1,
        });
      }
      slots.push({mes: r.mes, r});
    }
    return slots;
  }

  function selecaoRanking(grupos, estado, busca, ordenar, expandido) {
    const normalizar = v => v.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("pt-BR").trim();
    const termo = normalizar(busca);
    let lista = grupos.filter(g => normalizar(g.nome + " " + g.codigo).includes(termo));
    if (ordenar === "nome") lista = [...lista].sort((a, b) => colator.compare(a.nome, b.nome));
    const total = lista.length;
    if (!expandido && !termo && ordenar !== "nome") {
      lista = lista.filter((g, i) => i < 6 || g.codigo === estado.codigo || g.codigo === estado.comparar);
    }
    return {lista, total, temMais: lista.length < total};
  }

  return Object.freeze({SEM_CODIGO, AVISOS_AQUA, numero, mesLegivel, intervaloLegivel, ordinal, deOrdinal,
    nomes, contagem, serieDiaria, diasComDeteccao, filtrar, estadoInicial, gruposPeriodo, ranking, resumo,
    comparacaoAnual, linhaTempo, selecaoRanking, soma});
})();
