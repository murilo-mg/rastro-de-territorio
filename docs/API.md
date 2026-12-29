# API de consulta

## Worker publicado

O pacote Cloudflare inclui uma API no mesmo domínio do portal. A base é
`/api/v1`; o contrato OpenAPI fica em `/api/v1/openapi.json`. Exemplo:

```bash
curl 'https://SEU-WORKER.workers.dev/api/v1/serie?inicio=2025-08&fim=2026-07&municipio_id=1300086'
```

Essa API usa o catálogo estático versionado no deploy; só mostra os meses
presentes naquela versão. Ela aceita `GET` e `HEAD`, não habilita CORS,
envia `ETag` e restringe downloads aos artefatos permitidos. Os cabeçalhos de
segurança das respostas JSON são definidos pelo Worker, pois `_headers` só se
aplica a respostas de assets. Veja a [configuração de assets e rotas do Worker](https://developers.cloudflare.com/workers/static-assets/binding/)
e a [documentação de cabeçalhos](https://developers.cloudflare.com/workers/static-assets/headers/).

Atualizar dados no Worker exige gerar e revisar um novo `site/`, depois fazer
deploy do Worker com o catálogo e os arquivos juntos. A coleta mensal não roda
no Worker e não é acionada por uma requisição pública.

## API Python local

A API FastAPI local é uma interface somente de leitura sobre diretórios de resultados
verificados na partida. Ela não coleta dados nem lê arquivos arbitrários durante
uma requisição. Para iniciar localmente:

```bash
rastro servir site/resultados/<hash-da-execucao> --porta 8000
```

Passe uma pasta por mês. Para carregar um histórico, expanda os diretórios
`site/resultados/` em argumentos separados. Não passe revisões diferentes do
mesmo mês. A especificação OpenAPI fica em `/openapi.json`; a interface Swagger
interativa fica desabilitada. A API não habilita CORS por padrão. Uma aplicação
hospedada em outra origem precisa de uma allowlist explícita antes de fazer
consultas no navegador.

## Rotas

| Rota | Uso |
| --- | --- |
| `GET /healthz` | Estado do processo e quantidade de meses carregados |
| `GET /v1/periodos` | Períodos disponíveis, contagens e hashes |
| `GET /v1/municipios` | Referência municipal IBGE DTB 2025 |
| `GET /v1/serie?inicio=AAAA-MM&fim=AAAA-MM` | Contagem mensal do estado no intervalo |
| `GET /v1/serie?inicio=...&fim=...&municipio_id=1300086` | Série mensal de um município |
| `GET /v1/meses/{mes}/municipios?limite=50&offset=0&busca=` | Ranking paginado de um mês |
| `GET /v1/meses/{mes}/serie?municipio_id=1300086` | Série diária do estado ou município |
| `GET /v1/meses/{mes}/downloads/{arquivo}` | CSVs permitidos da execução |

Para o grupo sem código, use `municipio_id=sem_codigo`. A série diária inclui
todos os dias civis do mês e usa zero para dias sem registro dentro de uma
execução disponível. A série mensal intervalar lista os meses com resultados
em `meses_disponiveis` e os meses sem resultado em `meses_sem_resultado`; ela
nunca preenche lacunas como zero.

Exemplo de comparação em um intervalo:

```bash
curl 'http://127.0.0.1:8000/v1/serie?inicio=2025-08&fim=2026-07&municipio_id=1300086'
```

O retorno inclui o código de execução e o snapshot de cada ponto mensal para
permitir rastrear a contagem. `ETag` e `If-None-Match` atendem cache condicional.
As rotas aceitam `GET` e `HEAD`; escrita, corpo de requisição, host não
permitido, parâmetros fora do contrato e excesso de consultas são recusados.

## Semântica

- Um código municipal válido sem ocorrência em um mês disponível retorna zero
  para esse mês. Isso significa ausência de registros no CSV, não ausência de
  fogo ou cobertura adequada.
- Mês indisponível não significa zero; é explicitado na lista de lacunas.
- Contagens são observações registradas, não eventos únicos nem área queimada.
- A referência IBGE confere nomes e códigos, não a posição geográfica dos focos.
- SHA-256 verifica integridade dos bytes apresentados; não autentica a origem
  ou a validade científica do conteúdo.
- O contrato é versionado em `/openapi.json`; endpoints de leitura são
  compatíveis com cache por `ETag`.

## Artefato cartográfico estático (Dia 4)

O contrato HTTP v1 não foi modificado. A publicação inclui
`/mapa.html`, `/mapa.json` (esquema `versao: 1`) e
`/mapa-manifesto.json`. O JSON contém `periodos` com contagens
INPE, identidades da execução/snapshot, e `diagnostico` (nulo quando
ausente). Se disponível, o diagnóstico inclui classes, contagens
espaciais, pares divergentes, H3 r6 e distâncias agregadas.
`municipios` e `celulas` contêm paths e coordenadas **de tela**
em uma projeção EPSG:5880 generalizada, não GeoJSON nem posições
individuais. `viewbox`, `qualidade` e hashes documentam sua exibição.
Sem autenticação, processamento por requisição ou API adicional.
Não reutilizar o mapa com outro catálogo: validar `catalogo_sha256`.
Veja [Dia 4](DIA_4.md).

## Revisão do Worker no Dia 7

A API mantém o catálogo resolvido por binding ASSETS por até 60 segundos.
Requisições simultâneas podem carregar o catálogo separadamente. Falhas de
leitura não entram no cache. A série municipal responde 409 para matriz
indisponível e para linha ausente com total positivo, tamanho incorreto ou
soma incoerente. Um grupo sem registros e com matriz disponível pode exibir
uma série de zeros. A API local FastAPI permanece independente.
