# Publicação inicial no Cloudflare Pages

Estado em 16/12/2026: o portal estático está versionado em `site/` e pode ser
publicado como demonstração histórica de agosto de 2025. Não é uma atualização
automática dos dados. A origem e as limitações estão visíveis no portal e em
`VALIDACAO_REAL.md`; o CSV nacional original permanece fora do repositório e
do pacote público.

## Conectar o repositório

1. Entre no [painel Cloudflare](https://dash.cloudflare.com/) e abra **Workers & Pages**.
2. Escolha **Create application** e continue para **Pages**.
3. Selecione **Import an existing Git repository** e conecte sua conta GitHub.
4. Escolha `murilo-mg/rastro-de-territorio`.
5. No setup, configure:

   | Campo | Valor |
   | --- | --- |
   | Project name | `rastro-de-territorio` ou outro nome livre |
   | Production branch | `feat/portal-api-seguranca` para a primeira publicação desta versão |
   | Framework preset | `None` |
   | Build command | Deixe vazio |
   | Build output directory | `site` |
   | Root directory | deixe o padrão (`/`) |
   | Environment variables | nenhuma |

6. Inicie o deploy. O Pages deve mostrar a URL `*.pages.dev` do projeto.
7. Abra a URL e confira a página inicial, agosto de 2025, o total 1.842, os
   downloads e o caderno. Em DevTools > Network, confirme `index.html` e
   `_headers`; em Headers da resposta confira `Content-Security-Policy`,
   `X-Content-Type-Options`, `Referrer-Policy` e `X-Frame-Options`.

O branch `feat/portal-api-seguranca` já foi enviado ao GitHub. Os commits
posteriores nessa branch geram deploys automáticos enquanto ela estiver
configurada como branch de produção. Depois de integrar a branch à `main`,
altere a **Production branch** do Pages para `main` em Settings > Builds &
deployments > Branch control.

## Domínio próprio

Depois de conferir o endereço `pages.dev`, abra **Custom domains** no projeto,
adicione um domínio que você controla e siga a configuração DNS indicada pelo
Cloudflare. O endereço `pages.dev` já usa HTTPS. Não é necessário publicar a
API local para hospedar este portal estático.

## Limites desta publicação

- O portal contém agosto de 2025 apenas; não representa dados atuais.
- A cobertura observacional continua desconhecida e não há mapa ou validação espacial.
- O filtro municipal altera a contagem da tabela, enquanto downloads e cadernos
  preservam o mês completo.
- A origem do arquivo real é documentada como INPE, com acesso e hash em
  `VALIDACAO_REAL.md`. A identidade SHA-256 verifica integridade, não autentica
  o servidor ou o conteúdo científico.
- Esta branch inclui o código-fonte; o repositório não declara uma licença de
  código. As tabelas derivadas seguem a atribuição e a licença descritas no
  portal e em `DADOS.md`.
- A URL pública deve ser tratada como uma publicação acessível a qualquer pessoa.

Referências oficiais: [Git integration](https://developers.cloudflare.com/pages/get-started/git-integration/),
[build configuration](https://developers.cloudflare.com/pages/configuration/build-configuration/) e
[headers](https://developers.cloudflare.com/pages/configuration/headers/).
