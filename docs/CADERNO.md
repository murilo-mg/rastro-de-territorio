# Caderno local de resultados

O caderno permite explorar uma exportação existente no navegador, sem
servidor e sem reler o CSV nacional. JSON/CSV preservam os resultados; o HTML
apresenta contagens, comparação municipal, procedência e limitações.

## Fluxo

1. `rastro --csv ARQUIVO --mes AAAA-MM` ou `--snapshot PASTA --mes AAAA-MM`
   gera os seis arquivos das regras 5.
2. `rastro verificar PASTA` confere a consistência interna.
3. `rastro caderno PASTA` repete a conferência e publica o HTML.
4. O usuário abre o HTML, seleciona grupos, busca nomes/códigos e consulta o rastro.

O comando `rastro` vem da instalação descrita no [README](../README.md#instalar-e-processar).
Sem instalar, use `PYTHONPATH=src python3 -m rastro` na raiz do projeto.

O verificador não precisa do snapshot e não atesta que as contagens foram
calculadas a partir dele. Para reproduzir, reexecute o snapshot com as regras
e o perfil registrados e compare os resultados.

## Responsabilidades

| Módulo | Responsabilidade |
| --- | --- |
| `resultado.py` | Leitura limitada, esquema, hash, invariantes, matriz e igualdade dos CSVs |
| `territorio.py` | Referência IBGE preservada e conferência cadastral de código/nome |
| `caderno.py` | HTML, SVG, estilos e interação locais; publicação sem sobrescrita |
| `__main__.py` | Comandos, erros e resumo para terminal ou JSON |
| `execucao.py` e `agregacoes.py` | Resultados analíticos, matriz e manifesto |

Novas execuções usam manifesto 4, regras 5 e mês configurável, incluindo
matriz e referência. Resultados das regras 3 e 4 permanecem legíveis com
seus hashes originais. O HTML fica fora da exportação. O caderno versão 3 usa
`dados/cadernos/v3/`, ignorado pelo Git, preservando os HTMLs anteriores.

## Exploração e interpretação

A série geral mostra todos os dias do mês UTC, inclusive zeros, com eixo começando em
zero e tabela de valores exatos. Os indicadores gerais permanecem ligados
ao recorte completo.

Na comparação, selecione de um a três grupos. As séries vêm da matriz
município × dia calculada na execução, sem inferência a partir dos totais.
O gráfico usa contagens absolutas e o mesmo eixo para todas as séries.
Cores e padrões de linha distintos, legenda e tabela exata identificam os
grupos. O resumo apresenta total, participação no recorte, dias com detecções,
máximo diário e todas as datas UTC empatadas no máximo. Grupos repetidos são
desabilitados nos demais seletores.

O grupo sem código, se existir, pode ser consultado, mas é identificado como
não territorial. Códigos cadastrados sem observações não são acrescentados.
Resultados históricos sem matriz explicam a indisponibilidade da comparação.

A busca por código/nome, com ou sem acento, filtra somente a tabela municipal.
Ela não altera a comparação nem o gráfico geral. A ordenação usa contagem ou
código; empates de contagem usam código. O status informa grupos e detecções
visíveis. Todos os percentuais usam o total selecionado, inclusive sem código.

Todos os nomes da fonte são preservados. A coluna IBGE apresenta o nome
cadastral e distingue igualdade literal, equivalência após normalização,
divergência e código não encontrado. O quadro de qualidade separa ausências
de problemas opcionais; uma observação pode ter mais de um problema.

A referência é DTB 2025, data-base 31/12/2025, posterior ao recorte validado de
agosto de 2025. Ela não
identifica a edição usada pelo INPE nem testa a localização espacial dos
pontos. Contagens não são incêndios distintos, área queimada ou risco.
Detalhes em [REFERENCIA_MUNICIPAL.md](REFERENCIA_MUNICIPAL.md).

## Navegação e impressão

O HTML contém CSS e JavaScript próprios, sem bibliotecas de frontend, fontes
remotas, mapas ou chamadas HTTP automáticas. Funciona aberto por `file://`.
Links de referências só usam internet quando abertos pelo usuário.

Busca, ordenação, seleção e limpeza têm rótulos e são operáveis pelo teclado.
Regiões de status informam filtros e comparação. Tabelas e gráficos largos
rolam dentro da seção em telas estreitas. Sem JavaScript, todas as tabelas,
inclusive a matriz completa de todos os dias do mês por grupo, permanecem legíveis;
os controles ficam desabilitados.

A impressão mantém busca e comparação atuais. Os detalhes diários e de
procedência são abertos, inclusive a tabela diária da comparação. A matriz
completa não entra na impressão por sua largura; permanece no HTML e CSV.
Limpe a busca para imprimir todos os grupos. A paginação pode variar entre
navegadores; não é um PDF editorial com diagramação fixa.

## Limites e integridade

São suportados manifesto/regras/agregações `2/3/1`, `3/4/2` e `4/5/2`.
Os dois formatos históricos usam agosto de 2025; o novo formato aceita meses
do Amazonas com o satélite `AQUA_M-T`.
Cada JSON/CSV determinístico tem limite de 16 MiB; o contexto, 8 KiB.
O HTML tem limite de 32 MiB. O caderno aceita até 10.000 grupos e carrega as
agregações em memória; novas execuções limitam a agregação a 1.000 grupos.
Esses limites técnicos não indicam avaliação de desempenho no máximo.

Arquivos faltando, inesperados, divergentes ou malformados interrompem a
verificação. O CLI retorna 2 sem publicar HTML parcial. O contrato completo
está em [DADOS.md](DADOS.md#verificação-independente-e-caderno-local).

O HTML é determinístico para os mesmos arquivos exportados e gerador, sem
acrescentar horário atual ou caminho local. O contexto da primeira exportação
faz parte da apresentação, mas fica fora do hash da execução. Destinos
idênticos são reutilizados; divergentes são preservados e exigem outro nome.

A publicação usa arquivo temporário, `fsync` do arquivo e hard link atômico
no mesmo sistema de arquivos, sem substituir destino concorrente. Links
simbólicos no arquivo final e saída dentro da exportação são recusados.
Limites de concorrência e durabilidade permanecem descritos no contrato.

## Validação desta etapa

Na etapa original, 169 testes offline passaram com Python 3.12.14 no Linux.
Em 17/12/2026, a suíte passou com 212 testes Python; os testes da API Worker
também passaram em Node. Eles cobrem limites,
snapshots, identidade, agregações, referência adulterada, extração ODS
reproduzível, matriz com margens incoerentes, conferência cadastral alterada,
novos CSVs, leitura histórica, HTML/JSON, CSP, publicação, falhas e CLI.
O teste de navegador exercita o painel de 16 meses, as séries diárias e a busca
municipal, além do fallback sem JavaScript e da largura móvel.

| Resultado real nas regras 5 | Valor |
| --- | --- |
| Detecções selecionadas | 1.842 |
| Dias UTC | 31 |
| Códigos observados e encontrados na DTB 2025 | 50 |
| Sem código utilizável | 0 |
| Células da matriz, inclusive zeros | 1.550 |
| SHA-256 da execução | `3573d87642a023ee631c636da1dd19d94aa2c2c08756d02110801450e30d49ee` |

Uma contagem independente coincidiu com todas as células da matriz. O
registro do processamento original e da nova execução está em
[VALIDACAO_REAL.md](VALIDACAO_REAL.md).

A apresentação da etapa original foi exercitada em Chrome Headless 151.0.7922.34, em viewports
1440 × 1000 e 390 × 844. Apuí, Humaitá e Novo Aripuanã foram selecionados
juntos; as 93 contagens diárias exibidas coincidiram com os vetores exportados.
Foram conferidos totais, percentuais, máximos, seleção repetida desabilitada,
limpeza, independência entre busca e comparação, matriz sem JavaScript e
preservação da seleção na impressão. Não houve erros de JavaScript,
requisições HTTP automáticas ou transbordamento horizontal da página.
A paginação em outros navegadores e uma auditoria completa com tecnologias
assistivas permanecem sem validação sistemática.

Em 16/12/2026, o portal de agosto gerado das regras 5 também foi aberto no
Chromium em 390 × 844: total estadual 1.842, filtro de Alvarães 14, seleção
municipal restaurada após recarregar a URL e link para o caderno com total
1.842. Não ocorreram erros de JavaScript. Uma checagem automatizada do portal
no Chromium foi acrescentada ao CI: ela exercita dois meses sintéticos,
filtros, URL compartilhável, links de download, viewport móvel e fallback sem
JavaScript. O caderno ainda não tem cobertura de navegador automatizada
equivalente; auditoria com tecnologias assistivas permanece pendente.
