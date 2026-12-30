# Rastro de Território

Consulta reproduzível das detecções de fogo registradas no Amazonas, desenvolvida
por Murilo da Mota Gonçalves. O projeto preserva o CSV de entrada, registra
regras e hashes, gera tabelas e cadernos HTML locais e reúne meses verificados
em um portal estático. Há uma API de leitura opcional.

**Detecções não são incêndios distintos nem área queimada.** Zero indica
ausência de registros no recorte, e o CSV não informa a cobertura
observacional. O recorte atual fixa o estado `13` e o satélite `AQUA_M-T`;
o mês é configurável e usa UTC. A referência IBGE DTB 2025 confere códigos
e nomes. A camada geo opcional compara as coordenadas à malha oficial IBGE
2025, sem substituir a classificação original do INPE.

A validação preservada de agosto de 2025 encontrou 1.842 detecções em 50
códigos municipais informados pela fonte. O [registro da análise real](docs/VALIDACAO_REAL.md)
descreve a entrada e as regras anteriores. Reprocessar os mesmos bytes com
as regras atuais preserva as contagens e gera outra identidade de execução.

## Atlas histórico (Dia 10)

Abra **[Histórico](site/historico/index.html)** no portal: INPE de junho de
1998 a novembro de 2026 (299.315 detecções) e MapBiomas Fogo 5.1 de
1985 a 2025 (área queimada), com série anual/mensal interativa e os 62
municípios. A extensão compacta não altera a API v1 nem os cadernos de
resolução diária. As duas medidas representam fenômenos diferentes.
Consulte [método, reprodução e limites](docs/DIA_10.md).

## Instalar e processar

Requer Python 3.12 ou superior e Linux. O núcleo usa a biblioteca padrão;
as travas POSIX ainda não têm adaptação para Windows.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/rastro --csv testes/fixtures/focos_sinteticos.csv --mes 2025-08
```

Sem instalação, use `PYTHONPATH=src python3 -m rastro`. O comando cria ou
reutiliza um snapshot verificado, processa o CSV e exporta o resultado em
`dados/resultados/<execucao_sha256>/`. `--csv` e `--snapshot` são alternativas.
Use `--perfil mensal` para um CSV nacional real, `--snapshots` para mudar
a raiz dos snapshots e `--saida` para mudar a raiz dos resultados. O perfil
`fixture` aceita até 5 MiB e `mensal`, até 512 MiB; há limites adicionais
de linhas, campos, tempo, banco temporário e artefatos.

Para processar o arquivo real já preservado nesta instalação:

```bash
rastro --snapshot dados/snapshots/9420a1babbf627ef80d9b39ba1d8e2b656f88e98e11c622952094704be7106c3 --perfil mensal --mes 2025-08
```

Com as regras 5, o hash da execução é
`3573d87642a023ee631c636da1dd19d94aa2c2c08756d02110801450e30d49ee`.
Uma revisão posterior do arquivo oficial pode gerar outro snapshot.

## Inteligência geoespacial (Dia 3)

A camada opcional foi validada nos 16 meses do catálogo histórico (13.297
detecções). São 13.175 correspondências espaciais, 121 divergências e uma
detecção fora da malha. O diagnóstico não altera os resultados ou o portal
existentes. Consulte [metodologia, instalação e comandos geo](docs/DIA_3.md).

## Mapa territorial (Dia 4)

Abra [o mapa estático](site/mapa.html) a partir do portal publicado. Os
62 municípios, os 16 meses históricos, as camadas INPE, IBGE e H3 r6 e as
121 divergências podem ser explorados sem rede. Os 16 diagnósticos e
distâncias foram reproduzidos com os hashes do Dia 3. A malha simplificada
é só para exibição; o diagnóstico continua usando a geometria integral.
Consulte [metodologia, evidências e reprodução](docs/DIA_4.md).

```bash
rastro geo verificar mapa site
```

## Atlas editorial (Dia 5)

O [painel de investigação](site/index.html) sincroniza malha municipal, evolução
mensal, comparação de territórios e períodos, reprodução temporal, ranking e
cadeia de evidências. A página cartográfica detalhada do Dia 4 continua
disponível. Consulte [decisões técnicas, pesquisa e validação](docs/DIA_5.md).
As fontes do painel são separadas em HTML/CSS/JavaScript, empacotadas no
HTML final com CSP por hash e sem dependências de rede no navegador.

## Cartografia investigativa (Dia 6)

O painel agora inclui zoom, navegação por teclado, escala projetada reativa,
sondagem temporal e comparação entre a classificação municipal do INPE e a
atribuição espacial pela malha IBGE. O dado histórico é preservado, incluindo
a limitação de coordenadas relativas no SVG original. O protótipo MapLibre
fica isolado do site. Consulte [escopo, testes e próxima evolução](docs/DIA_6.md).

## Padrões de detecção e auditoria (Dia 7)

Em **Padrões**, compare as contagens diárias com os 14, 28 ou 42 dias
anteriores e consulte as células H3 com registros em vários meses. As
exclusões e os limites de interpretação acompanham os resultados.
Use `rastro auditar site` para conferir a publicação sem rede. O
[relatório do Dia 7](docs/DIA_7.md) detalha a pesquisa, a reprodução,
a restauração e o experimento óptico separado.

## Sensibilidade e divergências territoriais (Dia 8)

Abaixo de **Padrões**, consulte semanas completas, compare os dias
destacados nas três referências anteriores e examine os pares INPE/IBGE
e as distâncias exploratórias à divisa. As contagens e atribuições
originais são preservadas. Veja [pesquisa, metodologia e evidências](docs/DIA_8.md).

## Coletar, verificar e consultar

O coletor usa um endereço mensal fixo do INPE, aceita apenas meses encerrados,
limita tamanho e prazo, registra URL, acesso e hash, e só promove um CSV
validado. A coleta não processa nem publica o resultado:

```bash
rastro coletar --mes 2025-08 --saida dados/coletas
rastro --snapshot dados/coletas/2025-08-<sha256>/snapshots/<sha256> --perfil mensal --mes 2025-08
```

Depois, confira uma exportação e gere um caderno HTML autossuficiente:

```bash
rastro verificar dados/resultados/<execucao_sha256>
rastro caderno dados/resultados/<execucao_sha256>
```

O resultado contém `manifesto.json`, `contexto.json`, `por_dia.csv`,
`por_municipio.csv`, `por_municipio_dia.csv` e `conferencia_municipal.csv`.
O verificador confere esquema, hash, calendário, somas e igualdade dos CSVs.
Ele aceita resultados antigos das regras 3 e 4 com seus hashes originais.
O contexto da primeira exportação fica fora do hash da execução. A
verificação interna não autentica a origem científica do CSV.

Para criar uma consulta estática com um resultado verificado por mês:

```bash
rastro portal dados/resultados/<hash-agosto> dados/resultados/<hash-setembro> --saida dados/publicacoes/portal-1
```

Se o mês foi obtido por `rastro coletar`, informe o registro de aquisição
correspondente (repita a opção para cada mês):

```bash
rastro portal dados/resultados/<hash-agosto> --aquisicao dados/coletas/2025-08-<sha256>/aquisicao.json --saida dados/publicacoes/portal-1
```

Abra `dados/publicacoes/portal-1/index.html` no navegador ou hospede a pasta
completa. A página permite selecionar mês e município, registra a seleção na
URL, indica cobertura desconhecida e liga cadernos e downloads. Os filtros
alteram a contagem na tabela inicial; cada caderno e CSV mantém o mês inteiro.
O portal aceita uma execução por mês e preserva uma pasta de publicação já existente.
O catálogo vincula o registro de coleta ao mês, ao hash e ao tamanho do snapshot;
mostra a data de acesso registrada. Esse vínculo não autentica a resposta do INPE.

Para completar um histórico em lotes, o atualizador incremental reaproveita os
resultados já publicados em `site/resultados`, busca apenas os meses ausentes,
valida cada aquisição e execução e gera uma pasta de publicação nova:

```bash
rastro atualizar --inicio 2025-09 --fim 2026-11 --saida /tmp/rastro-publicacao-2
```

O intervalo é inclusivo, limitado a 120 meses encerrados. Aquisições já
preservadas em `dados/coletas` são reutilizadas. Nenhuma publicação existente
é substituída: confira os dados e o catálogo, então copie a pasta gerada para
`site/` em uma alteração revisada. Faça backfill em lotes pequenos; cada mês
exige download e validação. Veja [API e contrato HTTP](docs/API.md) para
consultas por intervalo, lacunas e paginação.

## Publicar no Cloudflare Workers

O diretório `site/` contém o portal estático e as execuções publicadas. O
`worker.mjs` expõe a API versionada em `/api/v1/`; `wrangler.jsonc` configura
assets estáticos mais rotas de API no mesmo Worker. O site inicial tem agosto
de 2025. O CSV nacional original não é publicado. Consulte o
[guia de publicação no Cloudflare](docs/PUBLICACAO_CLOUDFLARE.md).

Para regenerar `site/`, exporte o resultado real para uma pasta de publicação
nova, confira-o e gere o portal:

```bash
rastro verificar dados/resultados/3573d87642a023ee631c636da1dd19d94aa2c2c08756d02110801450e30d49ee
rastro portal dados/resultados/3573d87642a023ee631c636da1dd19d94aa2c2c08756d02110801450e30d49ee --saida /tmp/rastro-publicacao
```

Para preparar os meses ausentes, use o atualizador incremental documentado
acima. Confira os artefatos e substitua `site/` pela pasta gerada em uma
alteração revisada. Depois, na raiz do repositório:

```bash
node --test testes/worker.test.mjs
npx wrangler login
npx wrangler deploy
```

A API Worker no caminho `/api/v1/` serve o catálogo estático publicado. A API
FastAPI local carrega resultados verificados na partida e serve agregados e
downloads em memória. O comando local escuta em `127.0.0.1`:

```bash
.venv/bin/python -m pip install -e '.[api]'
rastro servir dados/resultados/<execucao_sha256> --porta 8000
```

Rotas locais: `/v1/periodos`, `/v1/municipios`,
`/v1/serie?inicio=AAAA-MM&fim=AAAA-MM`,
`/v1/meses/AAAA-MM/municipios`, `/v1/meses/AAAA-MM/serie` e
`/v1/meses/AAAA-MM/downloads/por_dia.csv`. A API é somente leitura,
limita consultas por cliente e não habilita CORS permissivo. Exposição
pública usa o Worker e HTTPS; o contrato e exemplos estão em [docs/API.md](docs/API.md).

## Testes e limites

```bash
python3 -m pip install -e '.[api]' 'httpx>=0.27,<1'
python3 -m unittest discover -s testes -p 'test_*.py' -v
node --test testes/worker.test.mjs testes/worker_publication.test.mjs
```

O CI instala as versões de `requirements-dev.lock`, executa `pip check`,
`pip-audit`, Ruff e a suíte. Também instala Chromium headless e roda
`python scripts/verificar_navegador.py`, que confere filtros, URL, séries,
busca municipal, downloads, layout móvel e acesso sem JavaScript. A suíte do mapa
confere camadas, zoom, seleção e CSP HTTP. Os testes
Node conferem a API Worker com catálogo isolado e com os 16 meses publicados.
Para repetir localmente:

```bash
python3 -m pip install -r requirements-dev.lock -e .
python3 -m playwright install chromium
python3 scripts/verificar_navegador.py
python3 scripts/verificar_mapa_navegador.py
```

A suíte cobre meses de 28, 29, 30 e 31 dias, compatibilidade histórica,
troca de bytes após verificação, limites de saída, coleta simulada, portal
e consultas HTTP. O CI instala a API para executar esses testes. A análise
real foi repetida com as regras 5: 594.309 linhas lidas, 1.842 selecionadas
e 50 grupos municipais.

O portal inclui mapa e diagnóstico espacial do catálogo verificado. Comparações entre
meses são descritivas; séries diárias sofrem influência de condições de
observação. A [FAQ do INPE](https://data.inpe.br/queimadas/faq/) apresenta
condições de uso e limitações dos dados. As tabelas derivadas distribuídas
por este projeto seguem CC BY-SA 4.0, com atribuição ao INPE e identificação
das transformações. Ainda não há licença definida para o código do projeto.

Documentação: [contrato dos dados](docs/DADOS.md),
[referência municipal](docs/REFERENCIA_MUNICIPAL.md),
[API](docs/API.md), [caderno](docs/CADERNO.md) e
[diagnóstico de evolução](docs/RETOMADA.md).

## Dia 9

[Experimento óptico com Sentinel-2](docs/DIA_9.md) e ícone da página inicial.
