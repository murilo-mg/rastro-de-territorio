# Diagnóstico inicial e plano de evolução

## Atualização em 30/12/2026 — Dia 10

Arquivo histórico agregado INPE 1998–2026 e MapBiomas Fogo 5.1 1985–2025,
com visualização anual/mensal e 62 municípios. A camada detalhada continua
com a retenção anterior. Ver [Dia 10](DIA_10.md), inclusive a remontagem
manual em cada nova publicação e as limitações científicas.

## Atualização em 27/12/2026 — Dia 5

Atlas editorial com mapa municipal integrado, filtros sincronizados, série mensal,
comparação de intervalos equivalentes, ranking corrigido e cadeia de evidências.
Corrigido erro de função indefinida na API Worker. Fontes de frontend separadas
e lint/testes JavaScript incluídos no CI. Ver [Dia 5](DIA_5.md), inclusive os
limites de validação e próximos passos; não considerar deploy realizado.

## Atualização em 23/12/2026 — Dia 3

Implementada a camada geo local opcional: malha oficial 2025 validada,
GeoParquet, Arrow em lotes, STRtree, classificação sem desempate, proveniência,
distância auxiliar e consultas DuckDB/H3. Os 16 meses foram reprocessados,
com 13.297 detecções e hashes de execução históricos reproduzidos. A camada
não altera o catálogo, API ou site atuais. Próximo passo: mapas e publicação
versionada de dados derivados. Ver [Dia 3](DIA_3.md) e as evidências.

## Atualização em 17/12/2026

Esta revisão substituiu a consulta simples por um painel de exploração com
resumo do recorte, série diária, ranking pesquisável, filtro de município,
metadados de execução e links para artefatos. A publicação local `site/` contém
agora 16 meses consecutivos de agosto de 2025 a novembro de 2026. Os quinze
meses novos foram coletados do endereço mensal fixo do INPE, validados e
preservados sob `dados/coletas/`; a montagem não publicou CSVs nacionais.

O comando `rastro atualizar --inicio AAAA-MM --fim AAAA-MM --saida PASTA`
reutiliza resultados existentes, coleta apenas os meses ausentes, processa e
gera uma publicação nova sem sobrescrever a atual. O lote foi montado em
`/tmp/rastro-backfill-preview`, conferido como catálogo v4 e então copiado para
`site/` após revisão. A API Cloudflare no `worker.mjs` expõe `/api/v1/*` sobre
esse catálogo; `wrangler.jsonc` configura a combinação Worker + assets e o
OpenAPI fica disponível em `/api/v1/openapi.json`. A API FastAPI local segue
disponível como serviço separado.

O teste Chromium conferiu a página de 16 meses, filtros, consulta municipal,
série diária, busca, URL compartilhável, downloads, largura móvel e fallback
sem JavaScript. Foram acrescentados testes Node para o roteador do Worker e
para o catálogo publicado. A página pública que o autor informou continua no
Cloudflare; esta alteração ainda precisa de novo deploy para que a API e o
histórico novo apareçam naquele endereço.

Pontos ainda pendentes: configurar uma rotina agendada de coleta e deploy,
medir a carga da API em produção, definir retenção e backup com restauração,
diagnóstico espacial e licença do código. A atualização permanece manual e
revisável; nenhum job dispara coleta ou publicação em background.

Este diagnóstico foi escrito em 19/10/2026, na revisão `77d59af`.
Direção informada pelo autor: **público geral consultando um painel na internet**.
As observações e caixas de tarefas abaixo registram o estado daquela revisão.

## Atualização em 16/12/2026

O trabalho local posterior corrigiu os achados A e B, adicionou limites ao
SQLite e às agregações, empacotou o comando `rastro` com a referência IBGE,
permitiu escolher o mês no Amazonas, criou coleta controlada do CSV mensal,
portal estático e API opcional de leitura. Os resultados das regras 3 e 4
continuam legíveis. A [documentação atual](../README.md) descreve os comandos
e as limitações dessas funções.
O portal agora aceita um registro de aquisição por mês, confere sua associação
ao snapshot e exibe a data de acesso no catálogo. Esse registro local não
autentica a origem remota.
Uma checagem automatizada do portal no Chromium passou localmente e foi
incluída no CI; o workflow também passou a executar `pip check` e `pip-audit`
sobre as dependências fixadas. Isso cobre os fluxos principais do portal, mas
não constitui auditoria de acessibilidade ou validação em vários navegadores.

Nesta retomada, os **210 testes passaram**, o pacote foi instalado e executado
fora da árvore do Git, e o snapshot real de agosto de 2025 foi reprocessado.
O resultado das regras 5 tem execução
`3573d87642a023ee631c636da1dd19d94aa2c2c08756d02110801450e30d49ee`,
com 594.309 linhas lidas e 1.842 detecções selecionadas; sua exportação
passou pelo verificador. Um portal local com esse mês também foi gerado.
`pip check` não encontrou dependências quebradas e `pip-audit` não encontrou
vulnerabilidades conhecidas nas versões de `requirements-dev.lock` nesta data.

A publicação na internet, a política de retenção e restauração,
a licença do código e o diagnóstico espacial continuam pendentes. O portal
atual mostra contagens mensais e downloads, sem mapa. Os itens marcados abaixo
devem ser lidos como o plano original, não como um checklist atualizado.

| Frente | Situação em 16/12/2026 |
| --- | --- |
| Núcleo, instalação e meses no Amazonas | Implementados; falta medir recursos com mais perfis de entrada |
| Portal e coleta | Funcionam localmente; atualização e hospedagem ainda são manuais |
| Procedência | Registro de coleta pode ser associado ao catálogo por hash; origem remota não é autenticada |
| Qualidade e segurança | 210 testes, lint, auditoria de dependências e teste do portal no Chromium passaram localmente; execução do CI remoto ainda não foi observada |
| Operação | Retenção, backup com restauração testada e publicação com rollback pendentes |
| Território | Conferência cadastral IBGE implementada; mapa e diagnóstico espacial pendentes |

## Direção do produto

O projeto já funciona como um caderno local reproduzível de detecções de fogo.
Seu diferencial é permitir explorar números com acesso à origem, às regras e
às limitações da análise. A direção sugerida é um **painel público sobre a
distribuição temporal e municipal das detecções de fogo no Amazonas**.

Na primeira versão pública, a pessoa deve conseguir responder:

- Qual período está disponível e até quando os dados foram atualizados?
- Quantas detecções foram registradas no estado e no meu município?
- Em quais dias elas se concentraram?
- Como municípios e períodos comparáveis se diferenciam?
- De onde vêm os números e o que eles permitem concluir?
- Como baixar as tabelas e reproduzir a análise?

Manter o foco inicial em detecções de fogo ajuda a terminar uma ferramenta
coerente. Chuva, desmatamento e outras camadas ambientais podem ter etapas
próprias depois, com contratos e fontes separados.

## O que existe e foi conferido

| Parte | Estado observado |
| --- | --- |
| Entrada | CSV local INPE, validação de campos, limites de bytes/linhas/campos/tempo |
| Preservação | Snapshot local identificado por SHA-256, quota e trava de criação |
| Processamento | Recorte, controle de IDs repetidos e acumulação em SQLite temporário |
| Análise | Contagens por dia, município e município × dia, ausências e divergências |
| Cadastro | 62 municípios da referência IBGE DTB 2025 preservada e verificada |
| Saída | Manifesto, CSVs, contexto de código e verificação de consistência |
| Interface | HTML offline, busca, comparação de até três grupos e impressão |
| Qualidade | 169 testes automatizados e workflow de testes offline |

Nesta revisão, os **169 testes passaram com Python 3.12.3 no Linux**.
As exportações reais das regras 3 e 4 passaram pelo verificador.
O CSV real foi reprocessado: 594.309 linhas, 1.842 selecionadas e manifesto
idêntico ao resultado já preservado, com execução
`62cd809c8b059aa98decc8640c8a7507a05d204f82529dc6f660a25e8f87ca92`.

Isso confirma o processamento do caso atual. Não mede cobertura de testes,
capacidade máxima, precisão científica ou segurança de uma futura hospedagem.
Esta revisão não repetiu os testes de navegador descritos em `CADERNO.md`.

## Principal distância até o produto público

O recorte está fixo em `leitor.py`: UF 13, agosto de 2025 e `AQUA_M-T`.
`agregacoes.py`, `execucao.py`, `resultado.py` e `caderno.py` também dependem
desse recorte; o HTML e o JavaScript têm textos e dimensões de agosto/31 dias.
A referência territorial só contém o Amazonas.
Portanto, adicionar apenas argumentos ao CLI não resolve a generalização.

Ainda faltam seleção de períodos, histórico publicado, uma entrada de
navegação para visitantes, downloads ligados à interface, atualização
operacional e hospedagem. Um único relatório histórico pode ser publicado
antes dessas ampliações, desde que seja apresentado claramente como tal.

O mapa exige uma escolha adicional: representar totais municipais ou pontos
individuais. As saídas atuais só preservam agregações; as coordenadas dos focos
selecionados não são exportadas. Um mapa de pontos precisa de um novo artefato
ou de persistência dessas observações. Um mapa municipal precisa da malha
e de uma associação explícita por código.

## Segurança e confiabilidade

### Proteções já presentes

- SQL usa parâmetros para os valores provenientes do CSV.
- O HTML escapa valores; o JSON embutido protege o fechamento de `script`;
  a interação usa `textContent` e a CSP restringe script, estilo e conexões.
- Há validação de JSON, hashes, somas, calendário e igualdade dos CSVs.
- A leitura de resultados recusa links simbólicos nos arquivos e arquivos
  especiais, usando abertura com `O_NOFOLLOW`, `O_NONBLOCK` e `fstat`.
- Publicações usam temporários e preservam saídas divergentes.
- O workflow limita permissões a leitura e não persiste credenciais no checkout.

Essas proteções devem ser preservadas na evolução. As garantias contra
links e alterações concorrentes variam entre módulos; não cobrem todos os
diretórios ancestrais nem um armazenamento controlado por outro processo.

### Achado A: os bytes processados podem divergir do hash declarado

**Confirmado por simulação controlada.** `executar_snapshot()` verifica o
snapshot e depois reabre `original.csv` pelo caminho para processá-lo.
Não calcula o hash da sequência efetivamente processada.

Na reprodução, uma cópia temporária da fixture foi alterada imediatamente
após a verificação, trocando `AQUA_M-T` por `OUTRO`. O processamento concluiu
com zero selecionadas, mantendo o hash da entrada original, que selecionaria
duas. A simulação usou uma interceptação da função de verificação para tornar
essa janela determinística; nenhum arquivo original do projeto foi alterado.

O cenário depende de outro processo ou usuário poder modificar o
armazenamento. Não demonstra um ataque remoto ao painel atual.
É relevante à promessa central de reprodutibilidade e à automação futura.

**Correção proposta:** vincular leitura, validação e hash ao fluxo de bytes
efetivamente consumido pelo parser, recusando a execução antes da publicação
se a identidade divergir. Trabalhar com descritores e validar arquivos
abertos ajuda a reduzir trocas de caminhos. Uma trava cooperativa sozinha
não impede alterações feitas por outros programas.

**Conclusão da tarefa:** teste de regressão simulando alteração após a
verificação e durante a leitura; nenhuma saída concluída pode declarar
o hash de bytes diferentes dos consumidos.

### Achado B: a exportação pode produzir resultado que o verificador recusa

**Confirmado com uma entrada sintética dentro dos limites atuais.**
`exportacao.py` não aplica o limite de 16 MiB por artefato exigido por
`resultado.py`. Nomes distintos e a expansão de Unicode no JSON aumentam
o tamanho das tabelas materializadas.

Reprodução: 800 observações selecionadas, IDs distintos, mesmo município,
nomes distintos formados por 1.900 letras `Á` e um sufixo de quatro dígitos.
Cada nome tem 3.804 bytes, abaixo do limite de 4 KiB por campo.

| Etapa | Resultado |
| --- | --- |
| CSV de entrada | 3.128.944 bytes, aceito no perfil `fixture` |
| Processamento | 800 detecções, execução concluída |
| Exportação | Publicada sem erro |
| `manifesto.json` publicado | 18.281.860 bytes |
| Limite do importador | 16.777.216 bytes |
| Verificação / geração do caderno | Recusa com `Arquivo excede o limite: manifesto.json` |

Esse caso testa robustez; não foi observado no CSV real preservado.

**Correção proposta:** compartilhar limites entre produtor e consumidor,
limitar cardinalidade/tamanho acumulado e recusar saídas incompatíveis antes
de publicar. Avaliar serialização incremental quando os volumes justificarem.
Somente aumentar o limite transfere o problema para memória e tamanho do HTML.

**Conclusão da tarefa:** toda exportação publicada deve poder ser verificada;
entradas acima da capacidade de apresentação devem falhar de forma controlada
e explicar o limite, sem deixar uma publicação inutilizável.

### Lacunas observadas no código e no contrato

| Lacuna | Efeito | Ação sugerida |
| --- | --- | --- |
| SQLite temporário sem quota/reserva própria | Esgotamento de disco no processamento | Diretório configurável, orçamento de disco e falha controlada |
| Sem orçamento global de RAM ou concorrência | Execuções simultâneas multiplicam consumo | Limitar tarefas ativas e medir picos de recursos |
| Cronômetros por etapa e cooperativos | Não há prazo máximo de ponta a ponta | Definir prazo operacional total e cancelamento |
| Resultados e HTML sem retenção/quota | Crescimento acumulado do armazenamento | Inventário, retenção explícita e limpeza de temporários abandonados |
| `fsync` dos arquivos, sem `fsync` dos diretórios | Durabilidade incompleta após queda de energia | Definir garantia exigida e persistir diretórios quando necessário |
| Hash cobre integridade, sem autenticação da origem | Conteúdo coerentemente refeito pode passar no verificador | Confiar na cadeia de publicação, preservar procedência e permitir reprodução |
| Actions referenciadas por tags | Revisão executada pode mudar com a tag | Fixar dependências do workflow e automatizar atualização |

A documentação oficial do [GitHub sobre uso seguro de Actions](https://docs.github.com/en/actions/reference/security/secure-use)
descreve lockfiles de dependências de workflows e, quando não adotados,
fixação por SHA completo. A medida deve ser escolhida conforme o suporte do
repositório; não há evidência nesta revisão de comprometimento das actions.

Para a publicação, configurar HTTPS, tipos de conteúdo corretos e as políticas
de segurança compatíveis com a hospedagem. A CSP atual foi feita para um HTML
offline sem conexões: um mapa com tiles remotos ou carregamento externo de
dados exige revisão consciente dessas permissões. Consultar a referência
de [cabeçalhos HTTP da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html).

## Qualidade territorial e interpretação

A comparação IBGE atual é cadastral: código e nome. As coordenadas só têm
checagem de faixas globais de latitude e longitude; não há ponto em polígono,
conferência de datum/CRS ou confirmação da malha usada pela fonte.
A DTB tem data-base posterior ao recorte analisado.

Antes de apresentar uma distribuição como espacialmente conferida:

1. Identificar e preservar malha, edição, CRS e condições de uso.
2. Definir como tratar fronteiras, pontos fora da malha e divergências.
3. Comparar município informado e município obtido espacialmente, preservando ambos.
4. Publicar a taxa e os tipos de divergência, sem corrigir a fonte silenciosamente.

A interface também precisa distinguir município sem registros no recorte,
falha de cobertura e indisponibilidade de dados. Os 12 municípios ausentes
dos 50 grupos observados não podem ser apresentados como municípios sem fogo.

Comparações históricas precisam registrar sensor, método e eventuais mudanças
da série. A [FAQ do INPE](https://data.inpe.br/queimadas/faq/) explica as
limitações das detecções e a necessidade de cautela em transições de sensores.
Ela contém informação histórica; sua leitura não valida automaticamente
qual sensor ou malha usar em todo período futuro.

Unidades, sentinelas, estabilidade dos IDs e condições de redistribuição
continuam exigindo conferência com os produtos específicos da fonte.
Definir uma licença para o código e documentar separadamente atribuição e
condições dos dados: não há arquivo `LICENSE` nesta revisão.

## Arquitetura sugerida para o painel

```text
Aquisição controlada dos arquivos oficiais
                ↓
Snapshots + procedência + configurações de análise
                ↓
Processamento offline + verificação + controle de recursos
                ↓
Resultados versionados + catálogo dos períodos disponíveis
                ↓
HTML, tabelas para download e visualização pública
```

Uma publicação estática atende à consulta de resultados pré-calculados.
Isso aproveita o gerador atual e mantém o custo de processamento independente
do número de visitantes. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)
é um exemplo de hospedagem de HTML/CSS/JavaScript; a escolha final deve
considerar limites, distribuição dos dados e controle de cabeçalhos.
Não foi criado serviço ou feita publicação nesta revisão.

API e banco persistente passam a fazer sentido quando houver consultas que
não caibam no catálogo pré-calculado, volumes maiores ou fluxos de edição.
A consulta pública inicial pode funcionar sem contas. Uploads públicos,
alertas pessoais e administração remota acrescentariam requisitos próprios
de autenticação, autorização e proteção contra abuso.

## Sequência de implementação

### Etapa 1 — Confiabilidade do núcleo

- [ ] Corrigir os achados A e B e adicionar regressões específicas.
- [ ] Medir tempo, pico de RAM e disco temporário com entradas representativas.
- [ ] Definir limites operacionais, concorrência e diretório temporário.
- [ ] Preparar instalação com `pyproject.toml`, comando `rastro` e inclusão das referências no pacote.
- [ ] Registrar versão distribuída, licença do código e procedimento de reprodução.

**Aceite:** instalação em ambiente limpo; fluxo completo verificável; falhas
de identidade ou recursos não publicam resultados concluídos; comportamento
e limites documentados. Validar também o pacote instalado fora da árvore do
Git, pois a referência hoje é localizada a partir do diretório do repositório.

### Etapa 2 — Períodos configuráveis no Amazonas

- [ ] Criar uma configuração de análise para intervalo, satélite e UF.
- [ ] Começar oferecendo outros meses no AM, mantendo explícita a limitação territorial.
- [ ] Propagar configuração para leitor, agregação, manifesto, verificador e HTML/JS.
- [ ] Preservar a leitura dos resultados antigos, sem reinterpretá-los com novas constantes.
- [ ] Validar fevereiro, meses de 30/31 dias, intervalos vazios e limites de datas.
- [ ] Definir comparação entre períodos e filtros que atualizem as visualizações indicadas.

**Aceite:** processar e consultar pelo menos dois meses sem editar código,
com datas corretas, resultados reproduzíveis e versões anteriores legíveis.
Expandir a outras UFs exige referências e escopo adicionais.

### Etapa 3 — Primeira versão pública utilizável

- [ ] Criar página de entrada e catálogo dos períodos disponíveis.
- [ ] Oferecer seleção de município/período e links que preservem a consulta.
- [ ] Ligar tabela e gráficos à seleção, explicando o alcance de cada filtro.
- [ ] Disponibilizar CSVs, metodologia e identificação da execução consultada.
- [ ] Exibir separadamente período observado, acesso à fonte e publicação.
- [ ] Informar dados desatualizados, períodos indisponíveis e limitações.
- [ ] Testar uso em celular, teclado, leitor de tela e navegadores escolhidos.
- [ ] Ampliar os testes de navegador: o CI já confere os fluxos do portal no Chromium; o caderno e outros navegadores ainda precisam de cobertura.
- [ ] Preparar publicação versionada, HTTPS e retorno à versão anterior.

**Aceite:** uma pessoa sem terminal encontra seu município, consulta o período,
entende o indicador e baixa a tabela no site. Uma publicação com falha mantém
a versão anterior acessível. A publicação inicial pode usar atualização manual.

### Etapa 4 — Atualização operacional

- [ ] Implementar aquisição oficial com timeout, limite de bytes, retentativas limitadas e temporários.
- [ ] Restringir destinos da coleta e registrar URL, acesso e metadados de resposta.
- [ ] Validar conteúdo antes de promover um resultado ao catálogo público.
- [ ] Definir frequência de atualização compatível com o produto da fonte.
- [ ] Manter registros de sucesso/falha, estado da última atualização e aviso ao mantenedor.
- [ ] Preservar versão anterior diante de erro da fonte ou mudança de esquema.
- [ ] Definir backup de snapshots/resultados necessários e testar restauração.

**Aceite:** falha na coleta não substitui dados válidos por página vazia nem
faz uma versão antiga parecer recém-atualizada; atualizações deixam rastro.

### Etapa 5 — Exploração territorial e expansão

- [ ] Preservar e conferir a malha municipal adequada ao período.
- [ ] Adicionar mapa municipal integrado à seleção e alternativa em tabela.
- [ ] Para mapa de pontos, criar saída específica de observações selecionadas.
- [ ] Implementar e publicar os diagnósticos espaciais antes de afirmar validação territorial.
- [ ] Ampliar comparações históricas com método e sensores documentados.
- [ ] Avaliar outras camadas ambientais conforme perguntas reais dos usuários.

**Aceite:** o mapa informa o que representa, usa referência identificada,
mantém acesso aos valores exatos e mostra limitações e divergências.

## Primeiro lote de trabalho recomendado

Começar pelas correções A/B, instalação e configuração de períodos no Amazonas.
Esse lote transforma o caso de agosto de 2025 em uma base reutilizável e
mantém o diferencial de reprodutibilidade. Em seguida, preparar a consulta
pública estática e validar sua compreensão com pessoas do público desejado.

Uma primeira versão pública completa pode ter escopo pequeno: períodos
definidos, municípios do Amazonas, contagens descritivas, comparação,
downloads, metodologia e atualização transparente. API, banco permanente,
alertas e múltiplos temas podem ser decididos com base no uso dessa versão.

## Atualização de estado — 26/12/2026

O Dia 3 implementou diagnóstico espacial independente e o Dia 4 publica
mapa municipal, grade H3 r6 e diagnóstico dos 16 meses. A comparação
com a malha não altera o INPE. A entrega também verifica a procedência
do mapa, as somas, os hashes, a simplificação e a CSP HTTP. Consulte
[Dia 3](DIA_3.md), [Dia 4](DIA_4.md) e
[evidências](evidencias/dia4.json). Os checklists acima são o diagnóstico
histórico inicial, não o estado atual de todas as tarefas.
As próximas prioridades são operação/publicação automatizada,
incerteza espacial e validação de novos produtos, mantendo a
confiabilidade do catálogo. O deploy e CI remoto precisam confirmação.

## Atualização de estado — Dia 6 (27/12/2026)

O Dia 5 foi publicado pelo mantenedor. O Dia 6 prepara a cartografia de
consulta e auditoria sem alterar os dados: navegação, escala, sondagem
temporal, comparação INPE/IBGE e diferença assinada. O experimento MapLibre
está isolado da produção e depende da malha georreferenciada e do pacote
WebGL para execução real. Consulte [Dia 6](DIA_6.md).

## Revisão do Dia 7 em 28/12/2026

O Dia 6 foi observado no site público e o CI de seu commit passou nos dois
trabalhos. A revisão do Dia 7 inclui triagem diária, recorrência H3, correções
no Worker, auditoria e recuperação do site. Os 16 manifestos foram reproduzidos
a partir dos snapshots locais. Pendem a execução do CI desta revisão, o teste
visual em navegador, a malha original para o experimento WebGL e a validação
óptica em cenas reais. Consulte [Dia 7](DIA_7.md).


## Atualização de estado — Dia 8 (29/12/2026)

A validação remota do Dia 7 passou no commit e6a36b8. O Dia 8 adiciona
contexto semanal, comparação de sensibilidade dos picos e investigação
das divergências com raios cumulativos. A publicação estática preserva
todos os dados e o formato do catálogo. Consulte [Dia 8](DIA_8.md).
A validação do novo CI, Chromium e geo completo continua necessária.
