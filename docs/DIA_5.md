# Dia 5 — Atlas editorial e investigação temporal

## Entrega

O atlas de entrada passa a apresentar a distribuição espacial e a evolução
mensal em conjunto. A escolha de território (seletor, mapa ou ranking) atua sobre
o mesmo estado da consulta. A escolha de mês, intervalo ou reprodução temporal
altera mapa, gráficos, métricas e classificação. A comparação de municípios usa
o mesmo eixo de contagem. O gráfico completo mantém o contexto fora do intervalo
em cor atenuada; o detalhe diário aparece apenas ao selecionar um mês.

A identidade visual é de atlas editorial: fundo mineral, verde de vegetação,
tons terrosos, títulos serifados e metadados de precisão. Não existe animação
automática, fundo sintético, transparência sobre o mapa ou coordenada inventada.
O mapa usa os SVGs municipais do Dia 4; área dos círculos é proporcional à
contagem e a escala relativa é fixa para todo o catálogo. O enquadramento amplia
também os símbolos. Os círculos não são posições de detecção nem área queimada.
O mapa detalhado anterior continua disponível e abre no último mês do recorte,
mantendo o município quando reconhecido.

O painel inclui seleção independente da execução para a cadeia de evidências:
origem registrada, timestamp UTC, hash do snapshot, hash da execução, referência
municipal, manifesto, contexto e link ao arquivo oficial quando a URL e o hash
registrados correspondem à entrada. A URL oficial pode servir uma revisão
posterior; somente os bytes do snapshot conferem ao hash publicado.

## Correções verificadas

- Dias com detecção: a série municipal é obtida da matriz município × dia.
  Não utilizar dias estaduais para um município. Se a matriz faltar para um
  grupo positivo, o total diário é desconhecido, e não zero.
- Ranking: calcula posições para municípios reconhecidos com registros no
  intervalo inteiro, antes de busca, comparação ou seleção. Códigos não
  reconhecidos e sem código não recebem posição.
- Comparação anual: exige todos os meses do intervalo correspondente e mesma
  fonte, estado e fuso de agregação. Dados sintéticos não são comparados.
  Base anterior zero não recebe percentual. Lacunas não são zeros.
- Avisos de cobertura: comunicado Aqua de 10 e 22/07 e 12/08/2026. Não há
  comprovação de quais áreas do Amazonas foram atingidas; as datas são avisos,
  não contagens imputadas nem evidência de ausência de fogo.
- API Worker: código municipal inválido em /api/v1/serie chamava uma função
  inexistente e podia resultar em resposta 500. Agora retorna 404 com detalhe
  consistente com o contrato. Novo teste cobre códigos desconhecidos e inválidos.
- Verificação do portal geo: matriz diária e disponibilidade vinculadas às
  agregações verificadas. A publicação valida pares index/CSP e mantém suporte
  à leitura do formato anterior (renderizador congelado em portal_legado.py).

### Regressão real — Parintins (1303403)

| Recorte | Detecções | Observação |
|---|---:|---|
| ago/2025 a nov/2026 | 247 | 52 dias com registro; posição 16 |
| set a nov/2025 | 42 | intervalo equivalente |
| set a nov/2026 | 189 | +350% em quantidade registrada, não risco |
| nov/2026 | 90 | maior mês no catálogo municipal |

As 16 exportações, seus cadernos, agregações e os hashes do mapa foram conferidos;
o catálogo JSON, CSVs, cadernos e artefatos e manifesto do mapa não foram alterados.
O index incorpora apenas a geometria de visualização municipal já pública.
A CSP permanece por SHA-256, sem CDN, connect-src ou unsafe-inline. A página
funciona via arquivo local; sem JavaScript, os artefatos ainda são acessíveis.

## Decisões de arquitetura

1. Python continua sendo o gerador verificável. Os arquivos de frontend agora
   ficam separados em src/rastro/frontend (HTML, CSS, modelo puro e controlador).
   A publicação concatena e embute as fontes, preservando a consulta offline.
2. SVG é apropriado para apenas 62 polígonos municipais e uma série mensal
   pequena. Não há ganho comprovado de FPS ao migrar esta escala para WebGL.
   Mantemos a futura migração como evolução independente; o modelo de consulta
   é reaproveitável e o mapa detalhado do Dia 4 não é substituído.
3. ESLint no-undef cobre o frontend e Worker. A versão 9.39.5 estava disponível
   no cache local e foi instalada com lockfile, mas o npm sinalizou fim de suporte;
   é ferramenta de desenvolvimento, não enviada ao navegador. Atualizar à versão
   suportada assim que o registro npm estiver acessível e rodar npm audit.
   O CI usa Node 24, npm ci, lint, testes JS e mantém os testes Python/Chromium.
4. Sem novo framework de SPA, backend, serviço pago, alteração de regras de
   seleção ou publicação de pontos individuais. Nenhum upload de CSV original.

## Pesquisa e próxima evolução

- [INPE — FAQ](https://data.inpe.br/queimadas/portal/pages/secao_informacoes/faq/index.html):
  o sensor de referência e a comparabilidade temporal importam; a contagem
  de detecções não equivale a número de incêndios. A troca de sensor cria
  descontinuidade. [Avisos oficiais](https://terrabrasilis.dpi.inpe.br/queimadas/portal/pages/secao_informacoes/avisos/).
- [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) (BSD-3-Clause):
  mapa vetorial/WebGL, estilos, câmera e seleção por feature-state. Em uma fase
  de expansão, gerar geometrias para tiles em CRS adequado, sem usar caminhos
  SVG projetados como lon/lat. Preservar alternativa estática, CSP, atribuição
  e orçamento de carregamento. [Exemplos](https://maplibre.org/maplibre-gl-js/docs/examples/).
- [PMTiles](https://docs.protomaps.com/pmtiles/) e [repositório](https://github.com/protomaps/PMTiles):
  tiles read-only solicitados por HTTP Range; para milhões de pontos ou
  arquivo multi-zoom, versionar e testar Range/cache/CORS no armazenamento.
- [deck.gl](https://github.com/visgl/deck.gl) (MIT): camadas de pontos/células
  e filtros GPU são candidatos quando a quantidade de observações justificar
  a medição de desempenho, não na cartografia municipal atual.
- [Observable Plot](https://github.com/observablehq/plot) (ISC) e
  [D3 brush](https://d3js.org/d3-brush): candidatos para seleção contínua de
  intervalos; o modelo sem DOM é reaproveitável. O controle atual é discreto
  e respeita as competências publicadas.
- [USGS — NBR](https://www.usgs.gov/landsat-missions/landsat-normalized-burn-ratio)
  e [Burn Severity Portal](https://burnseverity.cr.usgs.gov/glossary):
  o NBR utiliza reflectância no NIR e SWIR; cenas antes/depois requerem
  máscara de nuvens/sombras, calibração, datas e compatibilidade espacial.
  Não calcular cicatriz, dNBR ou severidade a partir do CSV de focos.
  A próxima fase deve validar cenas reais e armazenar procedência de rasters
  COG/STAC antes de incluir um comparador deslizante.
- Prioridades seguintes: backup verificável dos snapshots brutos, plano de
  transição do satélite confirmado com o INPE (sem concatenar sensores),
  histórico compatível, densidade por área municipal calculada em CRS
  apropriado, política de licença do código definida pelo titular e imagens
  orbitais com trilha de evidência. Não confundir área queimada com densidade
  de registros. Não há necessidade de shaders decorativos.

## Validação e reprodução local

```bash
npm ci --ignore-scripts --no-audit
npm run lint
npm test
npm audit
.venv/bin/ruff check .
.venv/bin/python -m unittest discover -s testes -p 'test_*.py' -v
.venv/bin/python scripts/verificar_navegador.py
.venv/bin/python scripts/verificar_mapa_navegador.py
.venv/bin/rastro geo verificar mapa site
```

Na preparação do patch, o núcleo Python e as suítes não dependentes da API local
passaram; a camada geo opcional não estava instalada. Os testes do Worker e do
modelo passaram, incluindo verificação do CSP e simulação de eventos DOM.
O FastAPI TestClient travou no ambiente restrito e o Chromium foi encerrado
pelo sandbox antes de abrir a página. Portanto não há validação visual real,
verificação geo integral ou execução de CI nova neste ambiente. Essas checagens
devem passar após aplicação, antes do deploy. O novo teste geo de adulteração
de matriz também depende da camada opcional. O npm estava sem acesso DNS;
a instalação do lint foi possível pelo cache, não a auditoria online. O mapa
estático e cadernos permaneceram byte a byte iguais ao Dia 4.

Para regenerar a publicação a partir dos resultados, usar o fluxo de Dia 4
(gerar portal e publicar mapa em diretório novo). Não substituir o site sem
conferir os hashes e a revisão. O patch muda exclusivamente fontes,
documentação, testes, dependências de desenvolvimento, Worker e index/CSP.
