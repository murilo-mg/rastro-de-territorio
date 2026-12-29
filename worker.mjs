const API_HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "DENY",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), usb=()",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Cache-Control": "public, max-age=60, must-revalidate",
};
const ARQUIVOS_PUBLICOS = new Set([
  "manifesto.json", "por_dia.csv", "por_municipio.csv",
  "por_municipio_dia.csv", "conferencia_municipal.csv",
]);
const OPENAPI = {
  openapi: "3.1.0",
  info: { title: "Rastro de Território · API pública", version: "1.0.0",
    description: "Agregados mensais verificados. Detecções não são área queimada; cobertura observacional desconhecida." },
  servers: [{ url: "/api" }],
  paths: {
    "/v1/status": { get: { summary: "Estado do catálogo", responses: { 200: { description: "Catálogo disponível" } } } },
    "/v1/periodos": { get: { summary: "Lista períodos carregados", responses: { 200: { description: "Períodos e hashes" } } } },
    "/v1/municipios": { get: { summary: "Referência IBGE DTB 2025", responses: { 200: { description: "Códigos e nomes municipais" } } } },
    "/v1/serie": { get: { summary: "Série mensal e lacunas explícitas", parameters: [
      { name: "inicio", in: "query", required: true, schema: { type: "string", pattern: "^20\\d{2}-(0[1-9]|1[0-2])$" } },
      { name: "fim", in: "query", required: true, schema: { type: "string", pattern: "^20\\d{2}-(0[1-9]|1[0-2])$" } },
      { name: "municipio_id", in: "query", schema: { type: "string" } },
    ], responses: { 200: { description: "Meses disponíveis e meses sem resultado" }, 422: { description: "Intervalo inválido" } } } },
    "/v1/meses/{mes}/municipios": { get: { summary: "Ranking municipal pesquisável e paginado", parameters: [
      { name: "mes", in: "path", required: true, schema: { type: "string" } },
      { name: "limite", in: "query", schema: { type: "integer", minimum: 1, maximum: 100 } },
      { name: "offset", in: "query", schema: { type: "integer", minimum: 0, maximum: 10000 } },
      { name: "busca", in: "query", schema: { type: "string", maxLength: 100 } },
    ], responses: { 200: { description: "Grupos municipais" } } } },
    "/v1/meses/{mes}/serie": { get: { summary: "Série diária do estado ou município", parameters: [
      { name: "mes", in: "path", required: true, schema: { type: "string" } },
      { name: "municipio_id", in: "query", schema: { type: "string" } },
    ], responses: { 200: { description: "Contagens por dia UTC" } } } },
    "/v1/meses/{mes}/downloads/{arquivo}": { get: { summary: "Baixa CSV permitido", responses: {
      200: { description: "Arquivo da execução" }, 404: { description: "Arquivo indisponível" },
    } } },
  },
};
// Um binding pode mudar entre invocações do mesmo isolate.
// Só valores resolvidos entram no cache. I/O continua pertencendo à requisição.
const catalogos = new WeakMap();
const VALIDADE_MS = 60_000;

function jsonBytes(value) {
  return new TextEncoder().encode(JSON.stringify(value));
}

async function responder(request, corpo, status = 200, extras = {}) {
  const bytes = jsonBytes(corpo);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const etag = `"${[...new Uint8Array(digest)].map(x => x.toString(16).padStart(2, "0")).join("")}"`;
  const headers = new Headers({ ...API_HEADERS, ...extras, ETag: etag, "Content-Length": String(bytes.length) });
  if (request.headers.get("if-none-match")?.split(",").map(x => x.trim().replace(/^W\//, "")).includes(etag)) {
    return new Response(null, { status: 304, headers });
  }
  return new Response(request.method === "HEAD" ? null : bytes, { status, headers });
}

async function obterCatalogo(request, env) {
  const assets = env.ASSETS;
  const agora = Date.now();
  const salvo = catalogos.get(assets);
  if (salvo && agora >= salvo.inicio && agora - salvo.inicio < VALIDADE_MS) return salvo.dados;
  const resposta = await assets.fetch(new Request(new URL("/catalogo.json", request.url)));
  if (!resposta.ok) throw new Error("Catálogo estático indisponível");
  const dados = await resposta.json();
  if (dados.versao_portal !== 4 || !Array.isArray(dados.resultados)
      || !Array.isArray(dados.referencia_municipal)) {
    throw new Error("Versão ou estrutura do catálogo incompatível");
  }
  if ((catalogos.get(assets)?.inicio ?? -1) < agora) catalogos.set(assets, {inicio: agora, dados});
  return dados;
}

function normalizar(texto) {
  return texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("pt-BR");
}

function resolverMunicipio(catalogo, id) {
  if (id === "sem_codigo") return null;
  return catalogo.referencia_municipal.find(m => m.municipio_id === id)?.municipio_id;
}

function encontrarMes(catalogo, mes) {
  return catalogo.resultados.find(r => r.mes === mes);
}

function mesValido(valor) {
  return /^20\d{2}-(0[1-9]|1[0-2])$/.test(valor);
}

function indiceMes(mes) {
  const [ano, numero] = mes.split("-").map(Number);
  return ano * 12 + numero;
}

async function endpointApi(request, env) {
  const url = new URL(request.url);
  if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);
  if (request.method !== "GET" && request.method !== "HEAD") {
    return responder(request, { detail: "API somente leitura" }, 405, { Allow: "GET, HEAD" });
  }
  if (url.pathname.length + url.search.length > 2048) return responder(request, { detail: "URL excede o limite" }, 414);
  if (Number(request.headers.get("content-length") || 0) > 0 || request.headers.has("transfer-encoding")) {
    return responder(request, { detail: "Corpo de requisição não permitido" }, 413);
  }

  const catalogo = await obterCatalogo(request, env);
  const [base, ...partes] = url.pathname.slice("/api/".length).split("/");
  if (base !== "v1") return responder(request, { detail: "Rota indisponível" }, 404);

  if (partes.length === 1 && partes[0] === "status") {
    return responder(request, { status: "ok", versao_catalogo: catalogo.versao_portal,
      periodos: catalogo.resultados.length });
  }
  if (partes.length === 1 && partes[0] === "openapi.json") return responder(request, OPENAPI);
  if (partes.length === 1 && partes[0] === "periodos") {
    return responder(request, { cobertura: "desconhecida", periodos: catalogo.resultados.map(r => ({
      mes: r.mes, deteccoes: r.deteccoes, execucao_sha256: r.execucao_sha256,
      snapshot_sha256: r.snapshot_sha256, recorte: r.recorte,
    })) });
  }
  if (partes.length === 1 && partes[0] === "municipios") {
    return responder(request, { referencia: "IBGE DTB 2025; conferência cadastral, não espacial",
      municipios: catalogo.referencia_municipal });
  }
  if (partes.length === 1 && partes[0] === "serie") {
    const inicio = url.searchParams.get("inicio"), fim = url.searchParams.get("fim");
    const municipioId = url.searchParams.get("municipio_id");
    if (!mesValido(inicio || "") || !mesValido(fim || "")) {
      return responder(request, { detail: "Informe inicio e fim como AAAA-MM" }, 422);
    }
    if (municipioId !== null && municipioId !== "sem_codigo"
        && (!/^13\d{5}$/.test(municipioId) || resolverMunicipio(catalogo, municipioId) === undefined)) {
      return responder(request, { detail: "Código não consta da referência municipal" }, 404);
    }
    const quantidade = indiceMes(fim) - indiceMes(inicio) + 1;
    if (quantidade < 1) return responder(request, { detail: "O mês final precisa ser igual ou posterior ao inicial" }, 422);
    if (quantidade > 120) return responder(request, { detail: "Intervalo limitado a 120 meses" }, 422);
    const disponiveis = [], ausentes = [];
    for (let i = 0; i < quantidade; i++) {
      const indice = indiceMes(inicio) + i, ano = Math.floor((indice - 1) / 12), mes = ((indice - 1) % 12) + 1;
      const chave = `${ano}-${String(mes).padStart(2, "0")}`;
      const r = encontrarMes(catalogo, chave);
      if (!r) { ausentes.push(chave); continue; }
      let deteccoes = r.deteccoes;
      if (municipioId !== null) {
        const codigo = municipioId === "sem_codigo" ? null : municipioId;
        deteccoes = r.municipios.find(g => g.codigo === codigo)?.deteccoes || 0;
      }
      disponiveis.push({ mes: chave, deteccoes, execucao_sha256: r.execucao_sha256,
        snapshot_sha256: r.snapshot_sha256 });
    }
    return responder(request, { granularidade: "mes", municipio_id: municipioId,
      inicio, fim, cobertura: "desconhecida",
      aviso: "Zero significa ausência de registros; meses sem execução não são imputados.",
      meses_disponiveis: disponiveis, meses_sem_resultado: ausentes });
  }
  if (partes.length >= 2 && partes[0] === "meses") {
    const mes = partes[1];
    if (!mesValido(mes)) return responder(request, { detail: "Mês inválido" }, 422);
    const r = encontrarMes(catalogo, mes);
    if (!r) return responder(request, { detail: "Mês indisponível" }, 404);
    if (partes.length === 3 && partes[2] === "municipios") {
      const limiteBruto = url.searchParams.get("limite") || "50";
      const offsetBruto = url.searchParams.get("offset") || "0";
      const busca = url.searchParams.get("busca") || "";
      if (!/^\d+$/.test(limiteBruto) || !/^\d+$/.test(offsetBruto)
          || Number(limiteBruto) < 1 || Number(limiteBruto) > 100
          || Number(offsetBruto) > 10000 || busca.length > 100) {
        return responder(request, { detail: "Parâmetros de paginação ou busca inválidos" }, 422);
      }
      const referencia = new Map(catalogo.referencia_municipal.map(x => [x.municipio_id, x.nome]));
      const grupos = r.municipios.filter(g => normalizar([
        g.codigo || "sem codigo", referencia.get(g.codigo), ...(g.nomes || []),
      ].filter(Boolean).join(" ")).includes(normalizar(busca)));
      grupos.sort((a, b) => b.deteccoes - a.deteccoes || (a.codigo || "~").localeCompare(b.codigo || "~"));
      const limite = Number(limiteBruto), offset = Number(offsetBruto);
      return responder(request, { mes, total_grupos: grupos.length, offset, limite,
        cobertura: "desconhecida", grupos: grupos.slice(offset, offset + limite) });
    }
    if (partes.length === 3 && partes[2] === "serie") {
      const municipioId = url.searchParams.get("municipio_id");
      if (municipioId !== null && municipioId !== "sem_codigo"
          && (!/^13\d{5}$/.test(municipioId) || resolverMunicipio(catalogo, municipioId) === undefined)) {
        return responder(request, { detail: "Código não consta da referência municipal" }, 404);
      }
      if (municipioId !== null && (r.matriz_disponivel === false || !Array.isArray(r.municipios_diarios))) {
        return responder(request, { detail: "Resultado sem matriz municipal diária" }, 409);
      }
      const codigo = municipioId === "sem_codigo" ? null : municipioId;
      const matriz = municipioId === null ? null : r.municipios_diarios.find(g => g.codigo === codigo);
      if (municipioId !== null) {
        const esperado = r.municipios.find(g => g.codigo === codigo)?.deteccoes ?? 0;
        const serie = matriz?.valores;
        if ((!matriz && esperado > 0) || (matriz && (!Array.isArray(serie)
            || serie.length !== r.dias.length || serie.some(n => !Number.isSafeInteger(n) || n < 0)
            || serie.reduce((s, n) => s + n, 0) !== esperado))) {
          return responder(request, { detail: "Série municipal diária inconsistente" }, 409);
        }
      }
      const dias = r.dias.map((d, i) => ({ dia_utc: d[0], deteccoes: municipioId === null ? d[1] : matriz?.valores[i] || 0 }));
      return responder(request, { mes, municipio_id: municipioId, cobertura: "desconhecida",
        aviso: "Zero significa ausência de registros, não ausência de fogo. Série diária descritiva.", dias });
    }
    if (partes.length === 4 && partes[2] === "downloads") {
      const arquivo = partes[3];
      if (!ARQUIVOS_PUBLICOS.has(arquivo)) return responder(request, { detail: "Arquivo indisponível" }, 404);
      const urlArquivo = new URL(`/resultados/${r.execucao_sha256}/${arquivo}`, request.url);
      const resposta = await env.ASSETS.fetch(new Request(urlArquivo, { method: request.method }));
      if (!resposta.ok) return responder(request, { detail: "Arquivo indisponível" }, 404);
      const headers = new Headers(resposta.headers);
      headers.set("Content-Disposition", `attachment; filename="${arquivo}"`);
      headers.set("X-Content-Type-Options", "nosniff");
      headers.set("Referrer-Policy", "no-referrer");
      headers.set("X-Frame-Options", "DENY");
      headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=(), usb=()");
      headers.set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'");
      headers.set("Cross-Origin-Resource-Policy", "same-origin");
      headers.set("Cache-Control", "public, max-age=60, must-revalidate");
      return new Response(resposta.body, { status: resposta.status, headers });
    }
  }
  return responder(request, { detail: "Rota indisponível" }, 404);
}

export default {
  async fetch(request, env) {
    try {
      return await endpointApi(request, env);
    } catch {
      return responder(request, { detail: "Falha interna na consulta" }, 500,
        { "Cache-Control": "no-store" });
    }
  },
};
