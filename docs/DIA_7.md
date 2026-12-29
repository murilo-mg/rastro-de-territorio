# Dia 7 do Rastro de Território

Revisão de 28/12/2026 sobre a base `4d811fca53d5f861371fee0e8e47969940379a90`.

## Resultado principal

O recorte do Amazonas tem 13.297 detecções AQUA_M-T em 487 dias UTC, de agosto de 2025 a novembro de 2026. Os 16 arquivos locais do INPE, com 988.216.945 bytes e 6.286.281 linhas de dados, foram reprocessados com o perfil mensal. Todas as identidades de execução e todos os manifestos coincidiram integralmente. A entrada de agosto de 2025 é local, sem registro de aquisição no catálogo. Os outros 15 meses têm aquisição registrada. A reprodução verifica o conteúdo preservado. Ela não autentica o servidor de origem nem verifica revisões posteriores dos CSVs.

O site público do Dia 6 respondeu com catálogo v4, 16 meses e as camadas de auditoria. Em Parintins foram conferidos 247 registros informados, 245 atribuídos espacialmente e 52 dias com registro. O [CI da base](https://github.com/murilo-mg/rastro-de-territorio/actions/runs/52130561533) concluiu os trabalhos de testes e geo. A revisão do Dia 7 ainda depende do próprio CI e de inspeção em navegador antes de publicação.

## Como explorar a revisão

Abra o arquivo `site/index.html` e selecione **Padrões**. O painel acompanha os filtros de território e período. A escolha da referência temporal e do mínimo de meses da grade fica na URL. Selecione uma data de pico para abrir o respectivo mês, com destaque no gráfico diário. Para voltar ao conjunto estadual, limpe os filtros.

### Quais dias merecem inspeção?

A triagem compara o número de detecções de um dia com uma janela de dias anteriores na mesma série. Os 14, 28 e 42 dias são alternativas experimentais de duas, quatro e seis semanas. A opção inicial de 28 dias equilibra extensão da referência e disponibilidade de observações. Ainda não há calibração contra eventos independentes.

| Dias anteriores | Dias avaliados | Histórico insuficiente | Aviso de imageamento | MAD zero | Picos |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 14 | 272 | 14 | 42 | 159 | 28 |
| 28 | 226 | 28 | 62 | 171 | 16 |
| 42 | 190 | 42 | 76 | 179 | 9 |

Cada linha separa os 487 dias entre avaliados e excluídos. Os picos estão contidos nos avaliados. O conjunto de dias elegíveis varia entre as janelas. Nove datas foram destacadas nas três opções. Em 10/10/2026 houve 494 registros. Em 03/07/2026 houve apenas 5 e o aumento também se destacou em relação à referência baixa. O maior total diário, 520 em 22/09/2026, apareceu nas janelas de 14 e 28 dias. A tabela mostra por que convém ler o valor absoluto e a mediana junto com o escore.

Para cada dia, `m` é a mediana das contagens anteriores e `MAD` é a mediana de seus desvios absolutos em relação a `m`. O escore é `0,6745 × (contagem − m) / MAD`. Destacam-se somente aumentos com escore estritamente maior que 3,5. O [NIST](https://itl.nist.gov/div898/handbook/eda/section3/eda35h.htm) apresenta o escore modificado para identificar possíveis valores atípicos. A janela passada e o corte unilateral são escolhas deste projeto. A [documentação do filtro de Hampel](https://search.r-project.org/CRAN/refmans/pracma/html/hampel.html) descreve outra estratégia, com janela centrada. Usamos somente o passado e preservamos cada contagem.

- Cada candidato exige histórico consecutivo. O início do filtro visual preserva a referência disponível antes dele. Uma lacuna de calendário reinicia o histórico.
- Registros sintéticos, série incompatível, município desconhecido e falta de matriz necessária impedem a classificação respectiva. Um dia com zero registros conserva esse valor. O MAD zero impede a divisão, mesmo que a contagem atual seja alta.
- Os [avisos do INPE](https://terrabrasilis.dpi.inpe.br/queimadas/portal/pages/secao_informacoes/avisos/index.html) apontam falhas parciais de imageamento na América do Sul em 10 e 22/07 e 12/08/2026. A extensão sobre o Amazonas permanece incerta. Por cautela, a triagem suspende o escore quando o candidato ou a janela inclui um aviso. Os 62 dias excluídos por esse critério na referência de 28 dias não representam 62 falhas confirmadas. A lista de avisos é estática e requer revisão a cada nova coleta.
- A cobertura observacional permanece desconhecida, inclusive nos demais dias. A contagem não mede incêndios distintos. Não há teste de hipótese, correção para múltiplas buscas, previsão, estimativa de risco ou ajuste sazonal. Em séries municipais esparsas, a referência frequentemente tem MAD zero.

O [estudo sobre o calendário de fogo na Amazônia](https://doi.org/10.1088/1748-9326/ac3aa3) examinou 2003–2019 e documentou variação espacial e temporal ligada à estação seca. O catálogo atual contém apenas quatro pares de meses homólogos entre anos. Uma análise sazonal precisa de série mais longa, controle de instrumento e cobertura e avaliação temporal fora da amostra. A [FAQ do INPE](https://data.inpe.br/queimadas/faq/), [Giglio, Schroeder e Justice (2016)](https://doi.org/10.1016/j.rse.2016.02.054) e o [fórum técnico NASA Earthdata](https://forum.earthdata.nasa.gov/viewtopic.php?t=5188) ajudam a interpretar limitações de detecção, nuvens e fumaça. As informações do MODIS contextualizam o sensor. Não estabelecem equivalência entre todos os produtos do INPE e os da NASA.

### Onde os registros se repetiram?

A recorrência conta meses distintos por célula H3 de resolução 6. A soma dos pares célula/mês em cada mês é conferida contra o catálogo. Meses alternados contam, e várias detecções no mesmo mês contribuem uma vez para a frequência. A seleção de município desativa essa análise porque as células podem cruzar divisas e o arquivo agregado não contém a interseção entre célula e município.

| Meses com pelo menos uma detecção | Células |
| --- | ---: |
| Exatamente 1 | 1.580 |
| Pelo menos 2 | 1.461 |
| Pelo menos 3 | 649 |
| Pelo menos 5 | 89 |
| Exatamente 7, máximo observado | 8 |

Os limiares se sobrepõem. A base tem 3.041 células com registros, sem denominador de todas as células do Amazonas. O mapa usa um ponto representativo já publicado por polígono. Marcas podem coincidir visualmente. A [documentação H3](https://h3geo.org/docs/core-library/restable/) registra a variação de área entre células da mesma resolução. Não se deve converter frequência em área, duração de incêndio ou densidade. Meses ausentes, soma inconsistente ou diagnósticos incompletos ou duplicados bloqueiam a visualização. Os totais estaduais seguem o município informado pelo INPE.

## Experimento de reflectância

O módulo `rastro.optica` recebe duas pequenas grades já alinhadas, norte para cima, sem rotação, em ordem de linha. As cenas precisam de identificadores distintos, ordem cronológica e correspondência de produto, CRS UTM, origem, dimensões e resolução. A verificação usa metadados declarados, sem registro automático das imagens. O limite de 65.536 pares é operacional.

- Sentinel-2 L2A usa B8A e B12 a 20 m, com classes SCL 4 e 5. A seleção conservadora pode excluir pixels escuros ou queimados. Veja as [bandas e máscaras](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S2L2A.html) e o [exemplo do Copernicus](https://documentation.dataspace.copernicus.eu/notebook-samples/openeo/NDVI_Timeseries.html).
- Landsat 8 ou 9 Collection 2 Level 2 usa SR_B5 e SR_B7 a 30 m. Exige QA_PIXEL compatível e QA_RADSAT zero. A reflectância precisa estar calibrada na entrada. No produto de reflectância citado pelo [USGS](https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products), aplica-se `DN × 0,0000275 − 0,2` após verificar os valores de preenchimento. Veja as [bandas de qualidade](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands).
- A rotina aceita reflectâncias finitas no intervalo de 0 a 1, uma escolha conservadora para este experimento. Calcula [NBR](https://www.usgs.gov/landsat-missions/landsat-normalized-burn-ratio) como `(NIR − SWIR) / (NIR + SWIR)` e dNBR como NBR anterior menos NBR posterior. Pixels inválidos em qualquer data, ou com denominador zero, permanecem ausentes. O resultado informa a fração válida e a mediana nos pares válidos.
- Só foram avaliadas amostras sintéticas. O experimento não baixa, lê ou reprojeta rasters e não aparece no site. Para validar em campo, preservar metadados, recortes e máscaras das duas datas, comparar amostras independentes por cobertura vegetal e avaliar omissão e comissão. A diferença espectral isolada não confirma queima. Ver [Key e Benson (2006)](https://research.fs.usda.gov/treesearch/24066). Para descoberta e leitura por janelas, foram examinados [PySTAC Client](https://github.com/stac-utils/pystac-client/blob/main/docs/usage.rst) e [rio-tiler](https://cogeotiff.github.io/rio-tiler/latest/advanced/mosaic_backend/). Nenhuma dependência nova entrou no site.

## Correções e operação

Duas falhas apareciam com as suítes do Worker no mesmo processo. O catálogo sintético de 2 meses podia ser reutilizado por um binding distinto com 16 meses, afetando a série e um download. A reprodução foi local, sem evidência de troca de dados na produção. O cache usa a identidade do binding, guarda só dados resolvidos e expira em 60 segundos. Falhas permitem nova tentativa. A matriz municipal incompleta ou inconsistente retorna 409. Consulte as [boas práticas do Cloudflare](https://developers.cloudflare.com/workers/best-practices/).

A camada de saldo espacial agora exige todos os meses esperados e diagnósticos únicos. O adaptador experimental recusa polígonos vazios, anéis abertos e posições incompletas. Veja [RFC 7946](https://www.rfc-editor.org/rfc/rfc7946) e [MapLibre](https://maplibre.org/maplibre-gl-js/docs/API/classes/Map/). O teste do adaptador usa simulação. A validação real de WebGL requer o pacote e a malha original georreferenciada, ausentes aqui.

### Conferência mensal e recuperação

Com o pacote instalado, o comando abaixo confere arquivos, somas, vínculos entre resultados e catálogo, cadernos, cabeçalhos e a reprodução das páginas. O retorno 0 indica série em dia, 1 indica meses encerrados ou diagnósticos pendentes e 2 indica erro. O último mês encerrado usa UTC. O comando pode ser chamado por uma rotina mensal. Agendamento, coleta e publicação automática permanecem desativados.

```bash
rastro auditar site
pasta=$(mktemp -d)
rastro auditar site --copiar-para "$pasta/backup"
rastro auditar "$pasta/backup" --copiar-para "$pasta/restaurado"
diff -qr site "$pasta/restaurado"
```

O exemplo ensaia uma restauração em diretório temporário. Para retenção, selecione um destino persistente fora do site e guarde a versão de código compatível. A cópia abrange apenas a publicação estática. Os snapshots, a malha, o código do Worker e os registros privados exigem retenção separada. Evite escritores simultâneos. Os hashes comprovam consistência interna. A verificação completa de geometria continua no comando geo.

## Evidências e reprodução

Na raiz do repositório, com os ambientes do projeto instalados, execute os comandos abaixo. A conferência independente lê os CSVs diários com Python e compara cada data com o resultado JavaScript nos testes. O [arquivo de evidências](evidencias/dia7.json) fixa o recorte desta revisão. Quando o catálogo mudar, revise as expectativas históricas e a lista de avisos antes de atualizar a referência.

```bash
export PYTHONPATH=src
python -m unittest discover -s testes -v
ruff check .
npm run lint
npm test
node --test --test-isolation=none testes/*.test.mjs
python scripts/conferir_sinais.py | diff -u docs/evidencias/dia7.json -
python scripts/verificar_navegador.py
python scripts/verificar_mapa_navegador.py
python -m rastro geo verificar mapa site
```

Nesta revisão passaram 224 testes Python e 37 Node. Os 14 testes Python do extra geoespacial foram ignorados por dependências ausentes. O ambiente bloqueou sockets. Para o TestClient em memória, o executor de testes limitou a espera do seletor a 20 ms sem alterar o código do projeto. Ruff, ESLint, empacotamento local, instalação fora da árvore, reprodução dos templates antigos e restauração dos 119 arquivos foram conferidos. O HTML principal passou de 533.830 para 772.993 bytes, abaixo de 1 MiB. A verificação estrutural de links, rótulos, IDs e CSP e a simulação do DOM não substituem avaliação de layout ou acessibilidade.

Pendem a execução do Chromium e do verificador geo completos nesta revisão, a auditoria atualizada de dependências em rede e o CI remoto. O teste de navegador foi ampliado para as novas interações. O catálogo, os dados e o manifesto do mapa, os resultados e os cadernos do Dia 6 foram preservados.
