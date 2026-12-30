# Dia 10 — Atlas histórico do fogo (30/12/2026)

## Escopo entregue

Nova página `site/historico/index.html`, acessível pelo link **Histórico** no
atlas. Mantém a publicação detalhada, os 16 cadernos, a série diária, H3,
diagnóstico espacial, evidências anteriores e API v1. O histórico não exige
um servidor de consulta, cadastro em serviço externo ou banco de dados.

| Fonte | Intervalo real | Anos apresentados | Meses válidos | Métrica |
|---|---|---:|---:|---|
| INPE (satélite de referência) | jun/1998–nov/2026 | 29 | 342 | Detecções |
| MapBiomas Fogo 5.1 | jan/1985–dez/2025 | 41 | 492 | Área queimada (ha) |

A interface apresenta 1985–2026, com seleção anual/mensal, do estado ou dos
62 municípios, mapa com bolhas proporcionais (mesma escala em todos os
períodos do indicador/granularidade), ranking, gráfico clicável e reprodução
com pausa. O mapa usa os limites IBGE de referência existentes, e sua grade
de fundo é apenas visual, não uma graticula georreferenciada. A reprodução
sincroniza seleção do período, gráficos e mapa. Movimento usa Web Animations
API com transform/opacity; respeita `prefers-reduced-motion`, para ao mudar
filtros ou ocultar a página e não depende de bibliotecas de CDN. Controles e
gráfico/mapa podem ser usados com teclado; a página se adapta ao celular.

## Aquisição, integridade e método

Foram efetivamente baixados 30 ZIP oficiais (28 do INPE e 2 do MapBiomas),
totalizando 103.888.962 bytes, e lidas as planilhas oficiais de estado e
municípios. `site/historico/fontes.json` fixa os URLs e SHA-256 dos arquivos,
dos quatro membros XLSM, do catálogo recente e da referência municipal.
Preservar os ZIP obtidos em armazenamento local fora do Git, se possível.
Não há CSV nacional bruto, microdados nem imagem de satélite servidos no
site. A aquisição e o processamento são reproduzíveis com o script abaixo.

### INPE

- 1998–2002: arquivo anual nacional de todos os satélites; filtrar Brasil,
  Amazonas, NOAA-12 até 03/07/2002 e AQUA_M-T a partir de 04/07/2002.
- 2003–2024: arquivo anual estadual do satélite de referência fornecido pelo
  INPE; validar ano, país, estado, nome municipal e intervalo das
  coordenadas. O arquivo pré-filtrado não contém a coluna de satélite.
- 2025: arquivo anual nacional do satélite de referência. Os cinco meses
  ago–dez disponíveis no catálogo anterior foram confrontados **por
  município** e total, sem divergências.
- 2026: agregados auditados do catálogo existente para jan–nov. Dezembro
  ainda não está fechado/publicado neste recorte. O histórico usa o
  município informado pelo INPE, não reatribui as coordenadas à malha.
- As linhas posteriores a 2002 têm identificadores validados como únicos
  dentro do ano. Os arquivos 1998–2002 não têm esse identificador;
  conservam-se as linhas fornecidas, sem deduplicação arbitrária.
- Os 62 nomes foram conciliados com a referência IBGE do projeto; todos
  têm registros em algum período, e não houve códigos desconhecidos nas
  séries importadas. Os resultados espaciais dos 16 meses recentes ficam
  no atlas detalhado; a localização de cada foco antigo **não** foi
  validada contra os polígonos nesta entrega.
- Resultado: 299.315 detecções nos 342 meses. Ano de 1998 tem sete meses,
  e 2026 onze, não são totais anuais completos. O próprio INPE alerta sobre
  descontinuidade com a transição NOAA-12/Aqua em 2002. Ausência de uma
  fonte mensal é representada por `null`; zero é contagem de registros,
  não comprovação de ausência de fogo. A fonte não informa cobertura
  observacional por município/dia para toda esta série.

Fonte de método: [FAQ Programa Queimadas, itens 7 e seguintes](https://data.inpe.br/queimadas/pages/secao_informacoes/faq/index.html).
Dados: [servidor público de arquivos anuais](https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/anual/).
Os links exatos por ano estão no manifesto.

### MapBiomas

A coleção Fogo 5.1 fornece estatística anual por uso/cobertura e estatística
mensal por recorte territorial, desde 1985 até 2025. O XLSM anual usa a
coleção 11 de cobertura da terra; a identificação da coleção de **fogo** é
5.1 conforme a documentação e a planilha READ_ME. O valor anual é a soma
das classes de cobertura mutuamente exclusivas presentes na planilha,
sem subtotais intermediários. O dado mensal é estimado com a data do
menor NBR (Normalized Burn Ratio) de cada pixel classificado como queimado
no ano; não constitui um inventário de eventos independentes. Não somar
áreas de anos diferentes como hectares únicos, pois uma área pode queimar
novamente. Não converter contagens INPE em hectares.

- As duas séries foram extraídas separadamente para o Amazonas e cada
  município, juntando código e nome oficiais (62/62).
- A soma dos 12 meses é comparada ao total anual independente; o total
  estadual é comparado à soma municipal em cada período.
- A publicação representa hectares com inteiros em centésimos (0,01 ha).
  A tolerância de 7 centésimos cobre o arredondamento de 12 parcelas e
  total; a tolerância de 32 centésimos cobre 62 parcelas e total. O
  máximo observado depois de arredondar é registrado em
  [dia10.json](evidencias/dia10.json).
- Meses de 2026 não são inventados. O mapa é municipal, não um mapa de
  cicatrizes em resolução de pixel; não exibe a evolução das divisas.
- XLSM são lidos somente com `openpyxl` em modo leitura e valores,
  sem execução de macros, sem vínculos externos e sem extração de
  caminhos de ZIP. Os hashes dos arquivos são conferidos antes da leitura.

Fontes: [MapBiomas anual](https://brasil.mapbiomas.org/iniciativas-e-produtos/fogo/mapeamento-anual/anual/)
e [MapBiomas mensal](https://brasil.mapbiomas.org/iniciativas-e-produtos/fogo/mapeamento-anual/mensal/).

## Arquitetura e formato

A limitação anterior de 120 meses continua válida para a camada detalhada
(cadernos, dados diários, API v1, publicação e retenção operacional). Não
aumentá-la cegamente: isso multiplicaria os artefatos pesados e as
consultas. A nova camada de agregados é independente e comporta o
horizonte histórico inteiro. O período final do INPE e as lacunas recentes
são determinados pelo catálogo auditado; o limite de segurança do formato
é o ano 2100. A coleção MapBiomas é fixada em 1985–2025 até uma revisão com
uma coleção nova. Para consultas históricas programáticas, usar o JSON/CSV
estático; não foram adicionados endpoints de longa duração à API v1.

- `dados.json` contém lista ordenada de códigos IBGE e linhas compactas
  por ano/mês. INPE: `[total_AM, ...62_municipios, sem_codigo]` (ou
  `null`); MapBiomas: `[total_AM, ...62_municipios]` em centésimos
  de hectare, com tabelas `anual` e `mensal`.
- O CSV tem `periodo`, `meses_disponiveis`, `estado_AM` e colunas
  identificadas pelo código municipal. O INPE tem ainda `sem_codigo`.
  Anos parciais são somas dos meses publicados e trazem sua cobertura;
  um mês ausente não tem contagem preenchida. CSV de área em hectares,
  separador decimal ponto, separador de campos vírgula.
- `fontes.json` identifica a aquisição; `manifesto.json` fixa os hashes
  do JSON, CSVs, fontes e HTML.
- O gerador obtém apenas agregados, e o HTML inclui dados, geometria
  municipal simplificada, CSS e JS. Sem `fetch`, sem chamada de API ao
  mudar o período, sem dependência de armazenamento pago. CSP com hashes
  restringe a execução e conexão externa; o mesmo HTML abre em disco.
- O verificador cartográfico agora também confere os arquivos históricos,
  sua coerência com o catálogo e a renderização determinística. A auditoria
  e seu backup abrangem os novos arquivos. As versões anteriores do atlas
  continuam verificáveis quando a pasta histórica não está presente.

Limites do plano gratuito consultados em 30/12/2026:
[Cloudflare Static Assets — cobrança](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/)
e [limites Workers](https://developers.cloudflare.com/workers/platform/limits/#static-assets).
O plano permite 20.000 assets por versão e 25 MiB por arquivo, e as
requisições de assets estáticos não acionam cobrança por requisição. O
`run_worker_first` existente cobre apenas `/api/*`. O histórico adiciona
seis arquivos, cerca de 1 MB; toda a publicação fica com 125 arquivos e
aproximadamente 7 MB, e o novo HTML tem cerca de 560 kB sem compressão
(~221 kB em gzip local; compressão real depende da entrega). A entrada
principal não carrega os dados históricos até o visitante abrir a página
dedicada. Não foi necessário contratar R2, D1 ou Workers Paid.

## Reproduzir e verificar

Não precisa baixar os arquivos oficiais para fazer deploy do patch;
os arquivos públicos gerados já estão versionados. Para reproduzir
a partir dos ZIP oficiais em uma instalação Linux:

```bash
python3 -m venv .venv-historico
.venv-historico/bin/python -m pip install -r requirements-historico.lock
PYTHONPATH=src .venv-historico/bin/python scripts/importar_historico.py \
  dados/historico-fontes --baixar --conferir
```

São cerca de 104 MB de downloads (e tempo de leitura das planilhas);
uma revisão silenciosa do arquivo oficial deverá falhar por hash,
não substituir o snapshot antigo automaticamente. O repositório não
inclui os ZIP; guardar uma cópia para garantir reprodução futura.

Verificação rápida, sem baixar dados brutos:

```bash
PYTHONPATH=src .venv/bin/python scripts/conferir_historico.py > /tmp/rastro-dia10.json
diff -u docs/evidencias/dia10.json /tmp/rastro-dia10.json
PYTHONPATH=src .venv/bin/python -m rastro geo verificar mapa site
PYTHONPATH=src .venv/bin/python -m rastro auditar site
PYTHONPATH=src .venv/bin/python -m unittest discover -s testes -p 'test_*.py'
npm run lint
npm test
PYTHONPATH=src .venv/bin/python scripts/verificar_historico_navegador.py
```

O CI também compara o resumo de evidência e executa o navegador.
A reprodução a partir dos ZIP originais foi executada na preparação
desta versão, confirmando os seis arquivos byte a byte.

### Atualizações seguintes (manuais)

Quando o fluxo existente gerar uma **nova** publicação cartográfica
com novos meses, não esquecer de adicionar a extensão antes do deploy:

```bash
PYTHONPATH=src .venv-historico/bin/python scripts/importar_historico.py \
  dados/historico-fontes --portal /CAMINHO/NOVO-PORTAL \
  --fontes site/historico/fontes.json --atualizar-catalogo
PYTHONPATH=src .venv/bin/python -m rastro geo verificar mapa /CAMINHO/NOVO-PORTAL
```

O novo catálogo não pode perder meses históricos já vinculados. Para
consolidar anos antigos conforme a janela detalhada envelhece, adquirir
os arquivos anuais oficiais novos e revisar explicitamente a versão do
snapshot (`--fixar` serve para primeira aquisição em novo portal);
não apagar os meses anteriores nem trocar hashes sem validação.
Regerar também `docs/evidencias/dia10.json` (ou criar evidência de
nova versão) quando a publicação mudar. Uma nova coleção MapBiomas
requer nova aquisição e conferência das classes/valores/anos. Não há
atualização agendada nem publicação automática nesta entrega.

## Limites e trabalho futuro

Não há diagnóstico espacial histórico individual, cubo de pixels
MapBiomas, análise por dia antes do catálogo detalhado nem comparação
entre todas as coleções MapBiomas. Uma próxima etapa natural é validar
os pontos históricos em lotes contra malhas com vigência adequada e
publicar comparação metodológica sem misturar as duas medidas. Os
avisos de cobertura e mudança de sensor permanecem visíveis.
