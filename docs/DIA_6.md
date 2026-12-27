# Dia 6 — Cartografia investigativa e telemetria

## Objetivo e estado

Transformar o mapa integrado do Dia 5 em instrumento de verificação territorial,
sem trocar o motor de dados nem confundir registros de detecção com incêndios,
área queimada ou certeza de localização. A consulta estática e sem rede continua
sendo o caminho principal. O mapa detalhado do Dia 4 e todos os cadernos são
preservados. Nenhum deploy é necessário para testar o lote localmente.

## O que entrou

- Câmara 2D sobre o SVG existente: aproximação limitada a 12×, deslocamento
  limitado à vista original, enquadramento de município e retorno à visão geral.
  Teclado (setas, +, -, Home), botões, arraste opt-in; o toque não sequestra
  a rolagem da página. Não há animação obrigatória.
- Escala métrica reativa calculada com a relação metros/unidade da projeção
  EPSG:5880 e a transformação real do SVG no viewport. Mira, leitura de
  posição e metadados tabulares. A simplificação tem tolerância de 750 m;
  a leitura é arredondada a quilômetros, não a centímetros. A versão antiga
  da geometria não registra origem projetada: a leitura é **relativa ao
  canto inferior esquerdo**. Não é latitude/longitude. Novas geometrias
  incluirão a origem projetada para leitura de E/N.
- Três camadas: contagem informada pelo INPE, agrupamento pela malha IBGE e
  diferença assinada (IBGE − INPE). Classes fixas −11 ou menos, −10 a −3,
  −2 a −1, zero, +1 a +2, +3 a +10, +11 ou mais; neutro para zero, azul
  para saldo negativo e terracota para positivo. Divergência individual
  não equivale ao saldo de um município: transferências podem se anular.
  Os indicadores do painel permanecem sempre da fonte INPE.
- Brushing & linking: sondagem de uma barra mensal mostra a camada do mês
  em prévia, sem alterar filtros, ranking ou indicadores. Mouse/foco em
  município e ranking destacam o mesmo território; ativação efetiva mantém
  a seleção e a URL do Dia 5. Na prévia, seleção por clique continua sendo
  explícita.
- Círculos com área proporcional à contagem e raio visual estável durante
  o zoom. Escala de símbolos comum a todo o catálogo. Camadas espaciais
  indisponíveis se faltar o diagnóstico de qualquer mês do intervalo;
  falta de diagnóstico nunca vira zero. Exposição apenas de agregados
  municipais, contagem sem atribuição, divergências e vínculos de hash.
- Separação da matemática da câmera e da auditoria no módulo
  `cartografia.js`. CSP por hash atualizada, sem rede ou CDN. Os artefatos
  publicados anteriormente do Dia 5 continuam aceitos por verificação
  byte a byte usando os templates congelados de referência.

## Validação do conjunto histórico

A publicação existente cobre ago/2025 a nov/2026 (16 meses), 62 municípios
e 13.297 detecções. Os diagnósticos contêm 13.175 correspondências, 121
divergências e uma detecção sem atribuição única, portanto 13.296 atribuídas
espacialmente. Os saldos municipais somam −1. Nenhum registro foi acrescentado
ou retirado. O mapa do Dia 4, mapa-manifesto, catálogo, resultados, cadernos e
CSVs permanecem idênticos aos do Dia 5.

## Engenharia e escolha do motor gráfico

Neste recorte, 62 caminhos SVG e 62 símbolos são suficientes para a visão
municipal. Não se justifica impor WebGL, tiles externos ou uma dependência
gráfica adicional ao painel de produção para esse volume. A atualização de
estado altera atributos de elementos existentes; a mira usa
`requestAnimationFrame`, o viewport usa `ResizeObserver`, e os gestos não
movem uma camada raster de alta resolução. O próximo aumento de volume
deve ser medido em dispositivos reais antes de trocar a arquitetura.

O adaptador experimental usa MapLibre GL JS (BSD-3-Clause), GeoJSON WGS84
com IDs estáveis e `setFeatureState` para atualizar cor e seleção sem
remontar a malha. A demonstração não usa nenhuma imagem ou provedor de
tiles externo. Mantém-se isolada em `experimentos/maplibre/`, não participa
do build ou CSP do site. Ela representa a contagem INPE; o mapa principal
segue como alternativa acessível e validada. **Não houve execução real do
MapLibre nesta sessão:** o pacote e a malha georreferenciada original não
estão disponíveis no ambiente. A identidade e o comportamento do adaptador
foram exercitados em testes com uma biblioteca simulada. O exportador precisa
do extra geo e de uma malha original validada; não é possível recuperar
coordenadas WGS84 a partir da geometria SVG histórica sem origem.

Para experimentar posteriormente, a partir da raiz do projeto:

1. Instale as dependências geo conforme [Dia 3](DIA_3.md) e prepare a malha
   oficial verificada. Use o diretório da malha que contém
   `municipios.parquet` e seu manifesto.
2. Exporte sem sobrescrever arquivos existentes:
   `PYTHONPATH=src python scripts/exportar_geojson_atlas.py CAMINHO_MALHA experimentos/maplibre/atlas.geojson`.
   O exportador valida a fonte e a simplificação antes de transformar
   EPSG:5880 para longitude/latitude WGS84 e gravar GeoJSON.
3. Instale o pacote localmente, em uma pasta isolada, com o npm:
   `npm install --prefix experimentos/maplibre --save-exact --ignore-scripts maplibre-gl`.
   Revise a versão resolvida e o lockfile antes de promover o experimento.
   Não há lockfile experimental entregue, pois não foi possível resolver
   o npm nesta sessão. A instalação não é necessária para o painel.
4. Sirva a raiz do projeto com `python3 -m http.server 8765 --bind 127.0.0.1`.
   Abra `http://127.0.0.1:8765/experimentos/maplibre/` (somente local).
   A demonstração exige WebGL, e recusa um hash de malha incompatível com
   o publicado no site.

Referências técnicas:
- [MapLibre GL JS — código e licença](https://github.com/maplibre/maplibre-gl-js)
- [MapLibre GL JS — GeoJSONSource](https://maplibre.org/maplibre-gl-js/docs/API/classes/GeoJSONSource/)
- [GeoJSON — RFC 7946](https://www.rfc-editor.org/rfc/rfc7946)
- [EPSG:5880 — referência de projeção](https://epsg.io/5880)
- [SVG viewBox — documentação](https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Attribute/viewBox)

## Limites e próximos passos

O foco atual é mapa e comparação territorial, não imagem orbital. Camada
raster COG, composições SWIR/NIR, comparação antes/depois e NBR/dNBR exigem
aquisição e registro de cenas ópticas (sensor, data, qualidade, nuvens,
resolução e método). Não inferir cicatriz, área ou avanço a partir de
contagem de focos. Depois da validação com usuários, avaliar tiles PMTiles
e deck.gl para volumes maiores; não incluir shaders, efeito de calor ou
movimento decorativo sem necessidade de investigação. Medir desempenho
em hardware móvel e verificar ingestão de dados reais antes de uma migração.

## Como conferir

```bash
npm test
npm run lint
PYTHONPATH=src python -m unittest discover -s testes
PYTHONPATH=src python scripts/verificar_navegador.py
rastro geo verificar mapa site
```

Os testes geo exigem o extra `geo`; o teste de navegador exige Playwright
e Chromium instalados. O último comando usa o mapa integrado e a
biblioteca geo; não é substituível por uma verificação só visual.

Resultado da preparação local em 27/12/2026:

- Python: 226 testes descobertos (212 aprovados, 14 ignorados por
  dependências geo ausentes), em duas execuções (núcleo e API).
- Node: 25 testes aprovados, incluindo câmera, dados territoriais, integração
  DOM, Worker, CSP e adaptador experimental simulado.
- Ruff e ESLint: aprovados.
- Chromium real (Playwright): aprovado, inclusive viewport 390×844,
  aproximação, deslocamento por teclado, escala e camadas.
- Renderização do Dia 5 reproduz o SHA-256 do HTML publicado anterior.
- A verificação com a malha original, o exportador GeoJSON e o teste real
  de WebGL não foram executados, devido às dependências e insumos ausentes.
