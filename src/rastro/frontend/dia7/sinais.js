"use strict";

// Triagem retrospectiva. Uma janela só usa os dias anteriores ao candidato.
const RastroSinais = (() => {
  const DIA = 86400000;
  const LIMIAR = 3.5;
  const JANELAS = [14, 28, 42];
  const natural = n => Number.isSafeInteger(n) && n >= 0;
  const compativel = r => r.sintetico === false && r.recorte?.satelite === "AQUA_M-T"
    && r.recorte.estado_id === 13 && r.recorte.fuso_agregacao === "UTC";
  function mediana(valores) {
    const v = [...valores].sort((a,b) => a-b), i = Math.floor(v.length / 2);
    return v.length % 2 ? v[i] : (v[i - 1] + v[i]) / 2;
  }

  function avaliar(serie, janela) {
    if (!JANELAS.includes(janela)) throw new RangeError("Janela inválida");
    const anteriores = [];
    let ultimo = null;
    return serie.map(({data, n, bloqueio}) => {
      const dia = Date.parse(data + "T00:00:00Z");
      if (!Number.isFinite(dia) || new Date(dia).toISOString().slice(0,10) !== data ||
          (ultimo !== null && dia <= ultimo)) throw new RangeError("Calendário inválido");
      if (ultimo !== null && dia - ultimo !== DIA) anteriores.length = 0;
      ultimo = dia;
      const atual = {data, n, motivo:null, z:null, pico:false};
      if (bloqueio || !natural(n)) atual.motivo = bloqueio || "dados";
      else if (anteriores.length < janela) atual.motivo = "historico";
      else if (anteriores.some(v => v.bloqueio === "dados")) atual.motivo = "dados";
      else if (anteriores.some(v => v.bloqueio === "aviso")) atual.motivo = "aviso";
      else {
        const valores = anteriores.map(v => v.n);
        atual.mediana = mediana(valores);
        atual.mad = mediana(valores.map(x => Math.abs(x - atual.mediana)));
        if (atual.mad === 0) atual.motivo = "constante";
        else {
          atual.z = 0.6745 * (n - atual.mediana) / atual.mad;
          atual.pico = atual.z > LIMIAR;
        }
      }
      anteriores.push({n, bloqueio:!natural(n) ? "dados" : bloqueio});
      if (anteriores.length > janela) anteriores.shift();
      return atual;
    });
  }

  function triagem(catalogo, estado, janela = 28) {
    const M = RastroModelo, avisos = new Set(M.AVISOS_AQUA);
    const serie = [];
    const reconhecido = !estado.codigo || catalogo.referencia_municipal.some(m => m.municipio_id === estado.codigo);
    for (const r of catalogo.resultados) {
      if (r.mes > estado.fim || M.ordinal(r.mes) < M.ordinal(estado.inicio) - 2) continue;
      const v = M.serieDiaria(r, estado.codigo);
      const valido = reconhecido && compativel(r) && (!estado.codigo || r.matriz_disponivel === true)
        && v && v.every(natural) && M.soma(v) === M.contagem(r, estado.codigo);
      for (const [i,[data]] of r.dias.entries()) {
        serie.push({data,n:valido ? v[i] : null,
          bloqueio:!valido ? "dados" : avisos.has(data) ? "aviso" : null});
      }
    }
    const dias = avaliar(serie, janela).filter(d => d.data.slice(0,7) >= estado.inicio);
    const motivos = {historico:0, dados:0, aviso:0, constante:0};
    for (const d of dias) if (d.motivo) motivos[d.motivo]++;
    return {dias, motivos, avaliados:dias.filter(d => d.z !== null).length,
      picos:dias.filter(d => d.pico).reverse()};
  }

  function recorrencia(mapa, resumo, codigo) {
    if (codigo) return {motivo:"A grade reúne o Amazonas inteiro. Selecione todos os territórios para consultá-la."};
    if (!mapa?.centros_h3) return {motivo:"Grade H3 indisponível nesta publicação."};
    if (resumo.lacunas || resumo.resultados.some(r => !compativel(r))) {
      return {motivo:"O recorte tem lacunas ou dados incompatíveis com a série AQUA."};
    }
    if (resumo.resultados.length < 2) return {motivo:"Selecione pelo menos dois meses para comparar a ocupação da grade."};
    if (!Array.isArray(mapa.periodos_espaciais)) return {motivo:"Diagnóstico espacial indisponível."};
    const porMes = new Map();
    for (const p of mapa.periodos_espaciais) {
      if (porMes.has(p.mes)) return {motivo:"Há diagnósticos espaciais duplicados."};
      porMes.set(p.mes,p.diagnostico);
    }
    const celulas = new Map();
    for (const r of resumo.resultados) {
      const d = porMes.get(r.mes), vistos = new Set();
      if (!Array.isArray(d?.h3)) return {motivo:"Falta diagnóstico H3 em parte do período."};
      let total = 0;
      for (const [id,n] of d.h3) {
        const centro = mapa.centros_h3[id];
        if (!natural(n) || !n || vistos.has(id) || !Array.isArray(centro)
            || centro.length !== 2 || !centro.every(Number.isFinite)) return {motivo:"Grade H3 inconsistente."};
        vistos.add(id);
        total += n;
        const item = celulas.get(id) || {id,centro,meses:[],total:0};
        item.meses.push(r.mes);
        item.total += n;
        celulas.set(id,item);
      }
      if (total !== r.deteccoes) return {motivo:"A soma da grade diverge da contagem do mês."};
    }
    const repetidas = [...celulas.values()].filter(c => c.meses.length >= 2)
      .sort((a,b) => b.meses.length - a.meses.length || b.total - a.total || a.id.localeCompare(b.id));
    return {ocupadas:celulas.size, repetidas};
  }
  return Object.freeze({avaliar, triagem, recorrencia, LIMIAR});
})();
