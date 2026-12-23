# Dia 3 — Inteligência geoespacial

23/12/2026. Camada opcional local, sem mudar regras 5, manifesto histórico,
portal estático nem API v1. Base: `05b1ae24b608661530949bc38748214818888957`.

## Decisão técnica

GeoParquet 1.1 (WKB, CRS explícito, Zstd) e PyArrow por lotes de 4.096
focos; Shapely/GEOS preparado + STRtree para predicado exato;
Pyogrio/GDAL para leitura dos ZIPs IBGE; PyProj/PROJ para CRS; DuckDB
embutido para agrupamentos SQL locais sem necessidade de carregar
extensões de rede; H3 resolução 6 para agregação, nunca para atribuição
de município. Núcleo original continua dependente apenas da biblioteca
padrão. O extra geo foi testado em Linux x86_64 / Python 3.12.

No laboratório com 100 mil pontos sintéticos, Shapely, SedonaDB e
DuckDB Spatial retornaram os mesmos 79.609 pares; o pipeline Arrow
original tomou 0,804 s e ~458 MiB em um ensaio. O benchmark comparativo
não representa todos os workloads: Shapely reutilizava geometrias
preparadas; DuckDB/SedonaDB reexecutavam SQL. SedonaDB e GeoPolars ficam
experimentais; PMTiles e MapLibre são uma próxima fase de mapas, não
dependências desta entrega.

## Instalar e adquirir

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-geo.lock -e '.[geo]'
source .venv/bin/activate
mkdir -p dados/ibge
BASE=https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/UFs/AM
curl --fail --proto '=https' --max-time 180 --max-filesize 134217728 "$BASE/AM_Municipios_2025.zip" -o dados/ibge/AM_Municipios_2025.zip
curl --fail --proto '=https' --max-time 180 --max-filesize 134217728 "$BASE/AM_UF_2025.zip" -o dados/ibge/AM_UF_2025.zip
rastro geo preparar --municipios dados/ibge/AM_Municipios_2025.zip --uf dados/ibge/AM_UF_2025.zip --saida dados/geo/malha-2025
rastro geo verificar malha dados/geo/malha-2025
```

O comando fixa hashes da edição oficial 2025, confere os bytes
efetivamente copiados, valida membros e tamanho do ZIP, extrai em
temporário privado, preserva os ZIPs e não repara/simplifica polígonos.
Uma alteração futura de fonte exige revisão explícita do hash, nunca
desabilitar a checagem. A cobertura validou 62 códigos DTB, 2.241.418
coordenadas e diferença simétrica vazia com a malha estadual na edição 2025.
A conferência não equivale à precisão legal dos limites.

| Fonte | SHA-256 |
|---|---|
| AM_Municipios_2025.zip | `6be84c61a9ad3c8510ea91b36a5da3b1860b580e5d3ddd29a6700c04a8e09b92` |
| AM_UF_2025.zip | `fe2ba73c325c8971332d7ac48e313b357dd279e8d4514281c7fcc49d7faaa3ed` |

## Diagnosticar

Exemplo com snapshot histórico de agosto de 2025 (ajuste o caminho
à sua instalação; `rastro coletar --mes 2025-08` informa o caminho):

```bash
SNAP=dados/snapshots/9420a1babbf627ef80d9b39ba1d8e2b656f88e98e11c622952094704be7106c3
rastro geo diagnosticar --snapshot "$SNAP" --malha dados/geo/malha-2025 --mes 2025-08 --crs-origem EPSG:4326 --saida dados/geo/2025-08
rastro geo verificar diagnostico dados/geo/2025-08
rastro geo consultar dados/geo/2025-08 --por comparacao
rastro geo consultar dados/geo/2025-08 --por h3_r6
rastro geo distancias --malha dados/geo/malha-2025 --diagnostico dados/geo/2025-08 --saida dados/geo/2025-08-dist
rastro geo verificar distancias dados/geo/2025-08-dist
```

CRS de origem obrigatório, declarado pelo operador; EPSG:4326 é a
hipótese do experimento (datum efetivo do CSV ainda não confirmado).
A alternativa EPSG:4674 deve ser usada apenas com evidência adequada.
Sempre lon/lat, `always_xy=True`. O valor de precisão declarado pelo
transformador não é a precisão física do foco. Coordenadas textuais
interpretadas como Decimal permanecem em colunas separadas e os bytes
originais continuam no snapshot. Conversão para float64 documentada.

O diagnóstico reexecuta o núcleo original para validar identidade,
lê novamente o mesmo CSV com os hashes esperados e mantém uma linha
por foco, na ordem original. A saída tem `source_id`, linha, tempo,
sensor, coordenadas, município informado, candidatos ordenados,
interiores, topologia, comparação, H3 e geometria pontual.
`covers` inclui borda e `contains` exige interior; nenhum desempate
forçado. Código ausente/ignorado pelo leitor não se transforma em
divergência automática. Classificação:

| Topologia | Comparação |
|---|---|
| interior_unico | correspondencia, divergencia, origem_ausente ou origem_nao_reconhecida |
| fronteira_exata | ambiguo_fronteira; todos os candidatos preservados |
| fora_da_malha | nao_comparavel |
| conflito_malha | indeterminado_topologia |

Os manifestos filhos ligam SHA da execução pai, snapshot, malha,
crs, versão, parâmetros, contagens e hash de cada artefato. A verificação
local checa integridade, GeoParquet, esquema, IDs únicos, ordem,
candidatos e somas; não autentica servidor nem substitui reprocessamento
independente. Pastas novas são publicadas por renomeação atômica no
mesmo filesystem; conflito de destino recusa overwrite. Não execute
em pasta compartilhada com escritores não confiáveis. Se um processo
for morto e deixar trava .NOME.geo.lock, remova-a somente após confirmar
que nenhum processo escreve nesse destino. Saídas e ZIPs ficam em
`dados/`, ignorados pelo Git; não publique CSV nacional ou malha bruta
no site. Sem autenticação remota e sem auditoria de segurança completa.

## Resultados — todo o catálogo existente

Tests com snapshots reais cujos 16 hashes coincidiram com o catálogo
histórico. Os 16 hashes de execução pai foram reproduzidos. Diagnósticos
e distâncias foram gerados e verificados separadamente. Evidências:
[JSON agregado](evidencias/dia3.json); não contém coordenadas individuais.

| Mês | Detecções | Correspondências | Divergências | Fora da malha |
|---|---:|---:|---:|---:|
| 2025-08 | 1842 | 1825 | 17 | 0 |
| 2025-09 | 942 | 939 | 3 | 0 |
| 2025-10 | 874 | 872 | 2 | 0 |
| 2025-11 | 271 | 270 | 1 | 0 |
| 2025-12 | 118 | 118 | 0 | 0 |
| 2026-01 | 18 | 18 | 0 | 0 |
| 2026-02 | 31 | 31 | 0 | 0 |
| 2026-03 | 41 | 41 | 0 | 0 |
| 2026-04 | 8 | 8 | 0 | 0 |
| 2026-05 | 39 | 39 | 0 | 0 |
| 2026-06 | 41 | 40 | 1 | 0 |
| 2026-07 | 122 | 122 | 0 | 0 |
| 2026-08 | 2231 | 2192 | 39 | 0 |
| 2026-09 | 3726 | 3684 | 41 | 1 |
| 2026-10 | 2271 | 2256 | 15 | 0 |
| 2026-11 | 722 | 720 | 2 | 0 |

Total: **13.297** detecções, 13.175 correspondências, 121 divergências
(0,91%), uma fora da malha, nenhuma em fronteira exata e nenhum conflito.
Não significa erro do INPE: versão da malha e incerteza posicional podem
alterar a atribuição. A edição 2024 foi ensaiada em agosto de 2025:
1.842 correspondências nessa edição, mas cobertura topológica reprovada;
as 17 divergências de 2025 são sensíveis à edição. A edição 2025 tem
cobertura válida e continua canônica. Não foi demonstrado qual edição
o INPE usou. O recorte só avalia focos declarados AM/AQUA_M-T, não
focos declarados fora do AM ou outros sensores.

Picos no ambiente de validação (Linux, AMD EPYC, Python 3.12.16,
processos separados): preparo ~438 MiB / 3,309 s, diagnóstico mensal
até 454 MiB / 13,619 s, distância mensal até 413 MiB / 0,822 s.
Pico de RAM e tempo máximo podem vir de meses diferentes; incluem
custo do processo, não coleta da rede. Não são garantia do notebook.
O diagnóstico relê o CSV nacional para preservar a identidade original.

Distância é mínimo planar dos segmentos municipais projetados em
EPSG:5880, armazenados como linhas fragmentadas (256 segmentos por
fragmento); inclui limites estaduais. É auxiliar e separada da
atribuição exata. Em agosto de 2025, 3, 4, 8, 9, 12 divergências
ficaram respectivamente até 250 m, 500 m, 1 km, 2 km, 3 km.
Nenhum desses raios foi adotado como limiar científico.
A comparação geodésica até o ponto mais próximo projetado na amostra
mostrou distorção; não equivale ao mínimo geodésico real. Calibrar
footprint/erro de sensor e projeções locais antes de converter
distâncias em faixa de incerteza. H3 não substitui PIP.

## Testes

```bash
python -m pip install -r requirements-dev.lock -r requirements-geo.lock -r requirements-geo-test.lock -e '.[geo]'
python -m unittest discover -s testes -p 'test_*.py'
node --test testes/worker.test.mjs testes/worker_publication.test.mjs
ruff check .
```

222 testes Python (212 anteriores + 10 geo, com 200 exemplos Hypothesis)
e 6 Node passaram localmente, assim como formatação, lint e verificação
de dependências. Geometrias sintéticas cobrem fronteira, vértice,
buraco, ilhas, concavidade, sobreposição, precisão float, CRS,
ordem, zero focos, adulteração de ZIP/Parquet e duplicata original.
O job geo executa testes offline sem baixar dados oficiais.
O CI remoto e o notebook do autor ainda precisam confirmar.

## Próximas etapas

Mapas públicos e publicação de dados derivados (PMTiles/MapLibre, cache,
API versionada, licença/atribuição e limites de payload); extensão
Spatial do DuckDB para consultas espaciais adicionais somente depois
de validar a assinatura e o custo; desmatamento PRODES/DETER e chuva
com contratos próprios. A página e API atuais não mostram diagnóstico
espacial até a próxima integração; os artefatos locais já permitem
consultas e futura geração de camadas. O módulo não presume causalidade
ambiental.

## Referências técnicas

- [IBGE Malhas Territoriais](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html)
  e [GeoFTP AM 2025](https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/UFs/AM/).
- [INPE FAQ Queimadas](https://data.inpe.br/queimadas/faq/) e nota
  [Base 2, 2018 (base histórica)](https://dataserver-coids.inpe.br/queimadas/queimadas/Publicacoes-Impacto/documentos/LanamentodaBase2defocosdequeimadevegetao.pdf).
- [GeoParquet 1.1.0](https://geoparquet.org/releases/v1.1.0/);
  [Shapely STRtree](https://shapely.readthedocs.io/en/stable/strtree.html)
  e [validação de cobertura](https://shapely.readthedocs.io/en/latest/reference/shapely.coverage_is_valid.html).
- [DuckDB Spatial Joins (2025)](https://duckdb.org/2025/08/08/spatial-joins);
  [issue #758](https://github.com/duckdb/duckdb-spatial/issues/758)
  (relato comunitário, não prova universal).
- [H3 region functions](https://h3geo.org/docs/api/regions/).
- [Pinto et al., ISPRS 2024](https://doi.org/10.5194/isprs-archives-XLVIII-3-2024-407-2024):
  avaliação MODIS/VIIRS; não transferir taxas de acurácia ao Amazonas.
