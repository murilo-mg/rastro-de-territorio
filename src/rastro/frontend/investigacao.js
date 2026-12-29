"use strict";

// Todas as decisões são descritivas e preservam as contagens de origem.
const RastroInvestigacao = (() => {
  const JANELAS = Object.freeze([14, 28, 42]);
  const RAIOS = Object.freeze([250, 500, 1000, 2000, 3000]);
  const SEM_COMPARACAO = Object.freeze(["nao_comparavel", "ambiguo_fronteira",
    "indeterminado_topologia", "origem_ausente", "origem_nao_reconhecida"]);
  const CATEGORIAS = ["correspondencia", "divergencia", ...SEM_COMPARACAO];
  const natural = n => Number.isSafeInteger(n) && n >= 0;
  const soma = v => v.reduce((a,b) => a+b,0);

  function sensibilidade(catalogo, estado) {
    const series = JANELAS.map(j => RastroSinais.triagem(catalogo, estado, j).dias);
    const dias = series[0].map((d,i) => {
      const valores = series.map(s => s[i]);
      // A mesma data deve ser julgada em todas as janelas.
      if (valores.some(v => v.data !== d.data || v.n !== d.n)) throw new RangeError("Séries incompatíveis");
      const picos = valores.filter(v => v.pico).length;
      const avaliadas = valores.filter(v => v.z !== null).length;
      return {data:d.data, n:d.n, valores, picos, avaliadas};
    });
    const candidatos = dias.filter(d => d.picos).sort((a,b) =>
      b.picos-a.picos || b.n-a.n || b.data.localeCompare(a.data));
    return {
      dias:dias.length,
      avaliadosEmTodas:dias.filter(d => d.avaliadas===3).length,
      candidatos,
      emTodas:candidatos.filter(d => d.picos===3).length,
      variaveis:candidatos.filter(d => d.picos<3 && d.avaliadas===3).length,
      incompletos:candidatos.filter(d => d.avaliadas<3).length,
    };
  }

  // Semanas civis UTC (segunda a domingo), sem completar lacunas com zeros.
  function semanas(catalogo, estado) {
    const dias = RastroSinais.triagem(catalogo, estado, 14).dias;
    const grupos = new Map(), avisos = new Set(RastroModelo.AVISOS_AQUA);
    for (const d of dias) {
      const data = new Date(d.data+"T00:00:00Z");
      data.setUTCDate(data.getUTCDate()-((data.getUTCDay()+6)%7));
      const segunda = data.toISOString().slice(0,10);
      const g = grupos.get(segunda) || [];
      g.push(d); grupos.set(segunda,g);
    }
    const completas = [];
    let parciais = 0, invalidas = 0;
    for (const [inicio,g] of grupos) {
      if (g.length !== 7) { parciais++; continue; }
      if (!g.every(d=>natural(d.n))) { invalidas++; continue; }
      completas.push({inicio,fim:g.at(-1).data,n:soma(g.map(d=>d.n)),
        avisos:g.filter(d=>avisos.has(d.data)).length});
    }
    // Uma semana inteira sem dias não aparece nos grupos. Meses ausentes são
    // informados no resumo do atlas; não se cria uma fila de semanas fictícias.
    return {completas,parciais,invalidas};
  }

  function espacial(catalogo, mapa, resumo, codigo = "") {
    const falha = motivo => ({motivo});
    if (!mapa || !Array.isArray(mapa.periodos_espaciais)) return falha("Diagnóstico espacial indisponível.");
    if (resumo.lacunas || !resumo.resultados.length) return falha("O recorte precisa de meses publicados sem lacunas.");
    const reconhecidos = new Set(catalogo.referencia_municipal.map(m=>m.municipio_id));
    if (codigo && !reconhecidos.has(codigo)) return falha("Selecione um município reconhecido ou o Amazonas inteiro.");
    const porMes = new Map();
    for (const p of mapa.periodos_espaciais) {
      if (porMes.has(p.mes)) return falha("Diagnósticos duplicados.");
      porMes.set(p.mes,p.diagnostico);
    }
    const pares = new Map(), ate = RAIOS.map(()=>0);
    let correspondencias=0, divergencias=0, naoComparaveis=0, comDistancias=0, divergenciasComDistancias=0;
    for (const r of resumo.resultados) {
      const d = porMes.get(r.mes), c = d?.comparacao;
      if (r.sintetico !== false || r.recorte?.satelite !== "AQUA_M-T" || r.recorte?.estado_id !== 13 ||
          r.recorte?.fuso_agregacao !== "UTC" || !c || !Array.isArray(d.pares_divergentes))
        return falha("Falta diagnóstico compatível em parte do período.");
      const valores = [c.correspondencia ?? 0,c.divergencia ?? 0,
        soma(SEM_COMPARACAO.map(k => c[k] ?? 0))];
      if (Object.entries(c).some(([k,n]) => !CATEGORIAS.includes(k) || !natural(n)) ||
          !valores.every(natural) || soma(valores)!==r.deteccoes || d.divergencias!==valores[1])
        return falha("Contagens do diagnóstico inconsistentes.");
      const vistos = new Set();
      const saidas = new Map(), entradas = new Map();
      let totalPares=0;
      for (const par of d.pares_divergentes) {
        if (!Array.isArray(par) || par.length !== 3) return falha("Pares territoriais inconsistentes.");
        const [a,b,n]=par, chave=a+"/"+b;
        if (!reconhecidos.has(a)||!reconhecidos.has(b)||a===b||!natural(n)||!n||vistos.has(chave))
          return falha("Pares territoriais inconsistentes.");
        vistos.add(chave); totalPares+=n;
        saidas.set(a,(saidas.get(a)||0)+n); entradas.set(b,(entradas.get(b)||0)+n);
        if (!codigo || a===codigo || b===codigo) pares.set(chave,{a,b,n:(pares.get(chave)?.n||0)+n});
      }
      if (totalPares!==valores[1] ||
          [...saidas].some(([a,n])=>n>RastroModelo.contagem(r,a)) ||
          [...entradas].some(([b,n])=>!natural(d.espaciais?.[b])||n>d.espaciais[b]))
        return falha("Os pares não correspondem às contagens territoriais.");
      correspondencias+=valores[0]; divergencias+=valores[1]; naoComparaveis+=valores[2];
      if (d.distancias !== null && d.distancias !== undefined) {
        const raios = d.distancias.ate_m, nums = RAIOS.map(v=>raios?.[v]);
        if (!raios || Object.keys(raios).length !== RAIOS.length ||
            !nums.every((n,i)=>natural(n) && n<=valores[1] && (!i || n>=nums[i-1])))
          return falha("Distâncias cumulativas inconsistentes.");
        comDistancias++; divergenciasComDistancias+=valores[1];
        nums.forEach((n,i)=>ate[i]+=n);
      }
    }
    const lista = [...pares.values()].sort((a,b)=>b.n-a.n||a.a.localeCompare(b.a)||a.b.localeCompare(b.b));
    return {correspondencias, divergencias, naoComparaveis, pares:lista,
      entradas:codigo?soma(lista.filter(p=>p.b===codigo).map(p=>p.n)):null,
      saidas:codigo?soma(lista.filter(p=>p.a===codigo).map(p=>p.n)):null,
      distancias:!codigo && comDistancias===resumo.resultados.length
        ? RAIOS.map((raio,i)=>({raio,ate:ate[i],acima:divergenciasComDistancias-ate[i]})):null,
      comDistancias, meses:resumo.resultados.length};
  }

  return Object.freeze({sensibilidade, semanas, espacial, JANELAS, RAIOS});
})();
