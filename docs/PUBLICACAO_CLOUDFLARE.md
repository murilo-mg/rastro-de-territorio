# Publicação no Cloudflare Workers

O repositório agora contém a configuração do Worker em `wrangler.jsonc`, o
roteador da API em `worker.mjs` e os arquivos estáticos em `site/`. O Worker
serve a API em `/api/v1/*` e encaminha os demais caminhos aos assets estáticos.
O `run_worker_first` fica limitado às rotas da API para manter os arquivos
estáticos no caminho direto de assets. Cabeçalhos de `_headers` protegem os
assets; as respostas geradas pelo Worker definem seus próprios cabeçalhos.

## Preparar e publicar

No terminal, na raiz do repositório:

```bash
node --test testes/worker.test.mjs
npx wrangler login
npx wrangler deploy
```

`wrangler login` abre a autenticação OAuth na sua conta Cloudflare. Revise o
nome `rastro-de-territorio` e a configuração `assets.directory = "./site"`
antes do deploy. Se esse nome já corresponder ao Worker publicado, o deploy
atualiza essa implantação; se não, o Wrangler cria outro Worker no escopo da
conta autenticada. A configuração habilita `workers.dev`.

Depois do deploy, confira:

```bash
curl -I 'https://SEU-WORKER.workers.dev/'
curl 'https://SEU-WORKER.workers.dev/api/v1/status'
curl 'https://SEU-WORKER.workers.dev/api/v1/openapi.json'
curl 'https://SEU-WORKER.workers.dev/api/v1/serie?inicio=2025-08&fim=2026-07'
```

O domínio público atual foi informado pelo autor como
`https://rastro-de-territorio.murilo-goncalves.workers.dev/`. O pacote da
versão com API também precisa ser publicado antes de `/api/v1/*` responder.

## Acrescentar meses

O primeiro deploy tinha apenas agosto de 2025. O `site/` versionado agora contém
16 meses até novembro de 2026. Para buscar novos meses ausentes, processar,
conferir hashes e gerar um pacote novo sem sobrescrever o atual:

```bash
rastro atualizar --inicio 2025-09 --fim 2026-11 --saida /tmp/rastro-publicacao-2
```

O intervalo é inclusivo e limitado a 120 meses encerrados. Aquisições já
preservadas em `dados/coletas` são reutilizadas. O comando pode baixar uma
quantidade grande de dados e levar tempo; execute lotes menores quando estiver
fazendo um backfill inicial. Confira o novo catálogo, manifesto e séries locais
antes da publicação. Só depois atualize o diretório `site/` e execute
`npx wrangler deploy`.

O Worker não coleta dados em tempo de requisição nem dispara atualizações
agendadas. Isso evita uma requisição pública alterar o catálogo e deixa a
revisão dos novos dados no fluxo de publicação.

## Limites e interpretação

- Detecções não são incêndios distintos nem área queimada. Cobertura de
  observação permanece desconhecida; meses ausentes ficam explicitamente
  identificados como lacunas.
- Os hashes registram a integridade dos artefatos, não autenticam o servidor
  que forneceu o CSV nem a validade científica do conteúdo.
- A API do Worker consulta o catálogo estático publicado e não permite escrita,
  CORS ou acesso a arquivos fora da lista de artefatos.
- O projeto não define licença para o código. As tabelas seguem atribuição e
  licença dos dados descritas em `DADOS.md`.

Referências oficiais do Cloudflare: [Workers Static Assets e bindings](https://developers.cloudflare.com/workers/static-assets/binding/),
[cabeçalhos em assets](https://developers.cloudflare.com/workers/static-assets/headers/),
[autenticação Wrangler](https://developers.cloudflare.com/workers/wrangler/commands/general/)
e [deploy Wrangler](https://developers.cloudflare.com/workers/wrangler/commands/workers/).

## Mapa territorial (Dia 4)

`site/mapa.html`, `site/mapa.json` e `site/mapa-manifesto.json`
são assets estáticos. O novo `_headers` conserva o bloqueio de conexões
e inclui os hashes dos scripts/estilos do portal, dos cadernos e do mapa.
Não utilize `unsafe-inline` nem permita CDN sem revisão. A publicação
continua sem R2, token, conta extra ou Worker de tiles. PMTiles exige
suporte a HTTP Range; os Static Assets não o fornecem automaticamente.
Antes de publicar, confira o catálogo e execute
`rastro geo verificar mapa site` e os testes de navegador.
Para novos períodos, regenere um portal-base, integre a malha e os
diagnósticos e promova o conjunto completo; não copie só o HTML.
O [Dia 4](DIA_4.md) detalha os comandos e os critérios de verificação.


## Extensão histórica (Dia 10)

A página `site/historico/index.html` e os cinco arquivos auxiliares são
assets estáticos. Não altere `run_worker_first: ["/api/*"]`: assim, as
consultas ao histórico não consomem o orçamento da API. Antes de publicar,
execute `python scripts/conferir_historico.py`, além da auditoria e dos
testes. Se o portal foi regenerado com novos meses, siga a seção de
atualizações do [Dia 10](DIA_10.md) para reinstalar/verificar a extensão
antes de trocar o site. Não envie os ZIP originais de dados ao Cloudflare.
