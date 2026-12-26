# Dia 4 — Publicação cartográfica e diagnóstico de divergências

26/12/2026. Base: `3159fce19d85382609c4c9e86315fa4f18a5f056` (Dia 3).
Entrega: mapa público estático dos 62 municípios do Amazonas e grade H3 r6,
conectado ao portal existente, com 16 resultados de agosto/2025 a novembro/2026.
Nenhuma regra histórica, CSV derivado, identidade de execução ou contrato
da API v1 mudou. Os arquivos nacionais e GeoParquet pontuais continuam
privados em `dados/` (ignorado pelo Git).

## Resultado e interpretação

Foram baixados novamente os dois ZIPs oficiais IBGE 2025 e os 16 CSVs
mensais INPE. Todos os SHA-256 de entrada coincidiram com as identidades
registradas no Dia 3. Reproduzidos **16 diagnósticos e 16 distâncias**
com os mesmos hashes; as somas são verificadas novamente contra cada
execução pai e o catálogo público. O coletor Python não conseguiu acessar a
fonte neste ambiente; os arquivos foram adquiridos via HTTPS/curl com
limites de tempo e bytes e comparados aos SHA-256 já fixados antes de criar
snapshots locais. Não se alterou a proteção contra redirecionamentos ou
certificados do coletor. A reprodução prova igualdade dos bytes com a
amostra anterior, não autenticidade científica nem observação completa.

| Indicador | Resultado |
| --- | ---: |
| Meses verificados | 16 |
| Municípios IBGE 2025 | 62 |
| Detecções no recorte AM/AQUA_M-T | 13.297 |
| Correspondências | 13.175 (99,08% do total) |
| Divergências | 121 (0,91%) |
| Fora da malha | 1 |
| Células H3 r6 distintas no período | 3.041 |
| Pares direcionados distintos nas divergências | 28 |

Os pares mais frequentes são *informado INPE → interior único IBGE 2025*,
não mudanças aprovadas de município ou erros confirmados:

| Par | Detecções |
| --- | ---: |
| Apuí → Borba | 35 |
| Apuí → Novo Aripuanã | 17 |
| Urucará → São Sebastião do Uatumã | 14 |
| Careiro → Careiro da Várzea | 9 |
| Manacapuru → Caapiranga | 7 |

A análise conjunta das 121 divergências mostra a seguinte distância
mínima planar até **alguma divisa municipal**, incluindo a estadual.
Os raios são cumulativos e exploratórios, não critérios científicos:

| Distância | Divergências | Fração |
| --- | ---: | ---: |
| até 250 m | 34 | 28,1% |
| até 500 m | 41 | 33,9% |
| até 1 km | 62 | 51,2% |
| até 2 km | 82 | 67,8% |
| até 3 km | 99 | 81,8% |
| acima de 3 km | 22 | 18,2% |

Não há inferência de que a divisa mais próxima seja a fronteira
entre o município informado e o atribuído. Sem confirmação do CRS
original, da malha histórica usada pelo INPE e do footprint do sensor,
o diagnóstico permanece descritivo. A distância não representa erro
posicional medido. Os códigos originais continuam nos resultados
históricos. Zero significa ausência de registros no recorte, com
cobertura observacional desconhecida. Veja o
[registro agregado verificável](evidencias/dia4.json).

## Arquitetura e escolha cartográfica

```text
Resultados históricos verificados ──┐
Malha IBGE íntegra (EPSG:4674) ──────┼─ preparação offline
Diagnósticos Parquet + H3 ───────────┤   + junção por IDs das distâncias
Distâncias EPSG:5880 ────────────────┘
                  ↓
    geometrias generalizadas + agregados
                  ↓
       mapa.json / mapa.html / manifesto
                  ↓
      portal estático (Cloudflare Assets)
```

- A malha integral continua no diagnóstico de ponto em polígono.
  A visualização é reprojetada para EPSG:5880 e simplificada como
  cobertura pelo algoritmo de Visvalingam–Whyatt (Shapely/GEOS);
  tolerância de 750 m **somente para generalização cartográfica**.
  Verifica cobertura, validade, polígonos não vazios e diferença
  simétrica relativa da área projetada por município (limite 3%).
  A transformação final para coordenadas SVG arredonda a 0,01 unidade
  de tela e não é destinada a medidas ou delimitação legal.
- Círculos com área proporcional à contagem absoluta e escala fixa
  entre meses, posicionados em pontos representativos dos polígonos
  (não são focos individuais). Isso evita interpretar um município
  grande como mais intenso por ocupar mais área visual. A tabela
  mantém os valores exatos. O usuário pode alternar entre código INPE,
  interior único IBGE e contagens H3. Células são agregação, não
  atribuição municipal ou área de fogo.
- A camada H3 inclui as células que contêm detecções do recorte,
  inclusive a observação fora da malha. Não se recortam artificialmente
  as células na divisa, pois isso alteraria a interpretação da contagem.
- O mapa usa SVG nativo e JavaScript local com filtros, zoom, seleção de
  município/célula, link à série diária, legenda fixa, resumo sem JS e
  downloads. Sem CDN, WebGL, token, mapa-base remoto, R2 ou backend de
  tiles. Os dois artefatos são limitados a 8 MiB cada e o orçamento de
  células distintas é 60 mil; há limite global de publicação de 128 MiB.
- Avaliamos PMTiles + MapLibre e mantivemos como evolução, não como
  dependência agora. Static Assets tem teto de 25 MiB por arquivo e
  não fornece HTTP Range/206 automaticamente. Para PMTiles, a alternativa
  correta é armazenamento que suporte Range (como R2) ou implementação
  de Range testada, evitando download completo do arquivo em cada tile.
  O recorte atual cabe em menos de 1 MiB de JSON por publicação; medir
  antes de adicionar infraestrutura e risco de custo. Revisar PMTiles
  quando o orçamento acima ou a experiência de zoom forem insuficientes.
  Antes de mudar: comparar bytes transferidos por sessão, TTFB,
  consumo de memória, consistência de ETag/Range, CORS, CSP e custo
  por requisição. Não foi contratado serviço adicional.

| Métrica | Resultado medido |
| --- | ---: |
| Vértices da malha original | 2.241.418 |
| Vértices da exibição | 23.180 |
| Redução em vértices | 98,97% |
| Maior diferença simétrica relativa por município | 1,496% |
| JSON cartográfico | 1.017.275 bytes |
| HTML autossuficiente | 1.043.750 bytes |
| Tempo de geração da publicação (uma execução) | 5,432 s |
| Pico RSS no processo de geração | 526.224 KiB (~514 MiB) |

As medições referem-se ao ambiente Linux/Python 3.12.16 da validação,
não ao notebook ou à rede do usuário. Tempo exclui coleta/reprocessamento
dos CSVs. O HTML contém os dados embutidos para uso offline; não usa o JSON
por rede durante a navegação. O JSON oferece download estruturado
independente. O catálogo original permanece byte a byte.

## Executar, reproduzir e publicar

O portal versionado em `site/` já contém os arquivos derivados. Confira
o mapa local abrindo `site/mapa.html` ou clicando no link do painel inicial.
Não é necessário instalar Python para consultar o HTML. Para verificar e
reconstruir, instale o extra geo conforme [Dia 3](DIA_3.md).

```bash
python -m pip install -r requirements-dev.lock -r requirements-geo.lock \
  -r requirements-geo-test.lock -e '.[geo]'
rastro geo verificar mapa site
```

O comando `publicar-mapa` recebe um portal-base **sem mapa**, malha
verificada e a lista dos diretórios de diagnóstico e distância. A
publicação é gerada em nova pasta (não sobrescreve a existente);
diagnósticos opcionais ausentes não são imputados: a camada INPE continua
funcionando, e as outras aparecem indisponíveis no respectivo mês.
Para reproduzir a versão histórica exata, construa o portal-base a partir
do commit do Dia 3; mantenha as aquisições no catálogo.

```bash
mkdir -p dados/dia4-base
git archive 3159fce19d85382609c4c9e86315fa4f18a5f056 site \
  | tar -x -C dados/dia4-base

# Ajustar diretórios locais para os artefatos verificados do Dia 3.
# Um diagnóstico por mês; a distância só entra se o diagnóstico correspondente entrar.
args=()
for mes in 2025-{08..12} 2026-{01..11}; do
  args+=(--diagnostico "dados/geo/$mes" --distancias "dados/geo/$mes-dist")
done
rastro geo publicar-mapa --portal dados/dia4-base/site \
  --malha dados/geo/malha-2025 "${args[@]}" \
  --saida dados/publicacoes/portal-dia4
rastro geo verificar mapa dados/publicacoes/portal-dia4
```

Caso os paths do Dia 3 sejam diferentes, use os diretórios correspondentes
e verifique seus manifestos. Para incorporar meses novos, primeiro gere
um novo portal-base pelo atualizador incremental; depois gere diagnósticos
dos novos snapshots e rode `publicar-mapa` novamente. Não reaproveite
o mapa de um catálogo antigo. Verifique o destino e compare o diff de
`site/` antes de promover seus arquivos e publicar no Cloudflare.
O Worker continua sem mudanças funcionais. O mapa possui
`versao: 1` e está disponível em `/mapa.json` como asset estático.

## Segurança, procedência e licença

O mapa deriva apenas de exportações verificadas e GeoParquet verificado.
A agregação confere códigos, somas de origem, espacial e H3; a junção com
distâncias usa ID e linha com cardinalidade igual e recomputa os cenários.
O manifesto contém hash da malha, catálogo e bytes do HTML/JSON; o
verificador compara os dados com as exportações e verifica hashes e
HTML reproduzível. A verificação do mapa publicado não refaz PIP ou
autentica a fonte: para isso, reproduzir com os snapshots e a malha
originais. Publicar somente a pasta nova após validação.

A CSP continua sem scripts de origem remota, sem `unsafe-inline`, sem
`connect-src` aberto. Os cabeçalhos globais passam a incluir os hashes
do caderno, do portal e do mapa; antes permitiam apenas os hashes
do portal, o que podia bloquear o caderno sob HTTP. Cada HTML tem
sua própria CSP mais restritiva. Os JSONs embutidos são inertes e
escapados; valores de interface são inseridos como texto. Não publicar
IDs, coordenadas individuais, CSV nacional nem malha bruta. H3 r6
oferece localização agregada aproximada, inclusive células com um
registro. O processo local pressupõe diretórios de confiança e não
constitui auditoria completa de segurança.

Dados de fogo derivados: INPE / Programa Queimadas, CC BY-SA 4.0.
Malha: IBGE, Malha Municipal Digital 2025, licença compatível com
CC BY 4.0 segundo a Nota Metodológica 01/2026, p. 9. O IBGE solicita
informar a generalização cartográfica; o mapa explicita projeção,
tolerância e transformação. A MMD não possui escala única definida
(p. 11) e não substitui delimitação legal/cadastral. A nota foi
consultada e seu hash está registrado nas evidências. O código do
projeto continua sem licença definida.

## Validação e próximos passos

- 226 testes Python (incluindo testes existentes, 200 exemplos
  Hypothesis e quatro novos testes de publicação), 8 Node;
  Ruff, pip check e pip-audit dos locks consultados passaram.
- Chromium verificou o portal antigo e o novo mapa local e via HTTP com
  CSP: seleção de períodos, três camadas, zoom, URL compartilhada,
  relações entre tabelas e mapa, links, caderno, layout de 390 px,
  fallback sem JS e ausência de requisições externas. Usou-se Chromium
  headless 158 via pacote de teste temporário, pois o download do browser
  Playwright 160 foi bloqueado no ambiente; o CI mantém Playwright fixado.
- O workflow inclui a regressão de navegador e a verificação do
  mapa publicado. CI remoto e deploy real ainda não executados.
- Próximo lote: automatizar publicação e acompanhamento de falhas;
  publicar comparação de versões de malha quando houver referência
  histórica validada e calibrar incerteza por sensor; comparar PMTiles
  quando crescer o recorte. PRODES, DETER e chuva exigem contratos próprios;
  não interpretar correlação como causalidade.

## Referências e pesquisa técnica

- IBGE, [Malha Municipal 2025](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html)
  e [Nota Metodológica 01/2026](https://www.ibge.gov.br/biblioteca/visualizacao/livros/liv102268.pdf).
- INPE, [FAQ do Programa Queimadas](https://data.inpe.br/queimadas/faq/)
  e [dados abertos](https://data.inpe.br/queimadas/dados-abertos/).
- Visvalingam e Whyatt (1993), *Line generalisation by repeated elimination of points*,
  [DOI](https://doi.org/10.1179/000870493786962263);
  [Shapely coverage_simplify](https://shapely.readthedocs.io/en/stable/reference/shapely.coverage_simplify.html).
- [Geographic Information Science & Technology Body of Knowledge — Common Thematic Map Types](https://gistbok-ltb.ucgis.org/current/concept/CV-04-011)
  (símbolos proporcionais versus coropléticos); [UBC Geography 372](https://blogs.ubc.ca/introcartography/files/2016/02/Lab-6-v2-Choropleth.pdf)
  (cautela com contagens brutas em coropléticos).
- [H3 — agregação](https://h3geo.org/docs/highlights/aggregation/)
  e [hierarquia/contensão](https://h3geo.org/docs/highlights/indexing/).
- Bastarrika et al. (2024), *An automatic procedure for mapping burned areas globally using Sentinel-2 and VIIRS/MODIS active fires in Google Earth Engine*,
  [DOI](https://doi.org/10.1016/j.isprsjprs.2024.08.019).
  Cicatriz/área queimada exige método e dados próprios; não se transferem
  estimativas do artigo ao Amazonas deste recorte.
- [Protomaps PMTiles](https://github.com/protomaps/PMTiles),
  [protocolo MapLibre](https://maplibre.org/maplibre-gl-js/docs/examples/pmtiles-source-and-protocol/),
  [R2/Range](https://docs.protomaps.com/pmtiles/cloud-storage),
  [limites Cloudflare](https://developers.cloudflare.com/workers/platform/limits/)
  e [limitações de Static Assets](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/).
  A consulta de exemplos e implementações públicas fundamentou a
  comparação; não foi feito benchmark PMTiles neste lote.
