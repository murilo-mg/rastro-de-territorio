# Dia 8 do Rastro de Território

Revisão de 29/12/2026 sobre `e6a36b841fbc48d33ac5a5f401b6ee34c71735ac`.
O recorte permanece AQUA_M-T, Amazonas, UTC, agosto de 2025 a novembro de 2026.
Os [testes do Dia 7](https://github.com/murilo-mg/rastro-de-territorio/actions/runs/52437951369)
passaram no GitHub. O catálogo, seus resultados, cadernos, mapa e manifesto
foram preservados. A revisão altera apenas as fontes da interface, seu HTML
empacotado, CSP, verificação e documentação.

## Investigar antes de interpretar

O novo painel **Sensibilidade temporal** acompanha os filtros do atlas.
Primeiro apresenta a contagem de semanas completas, segunda a domingo UTC,
dentro do recorte escolhido. Não há imputação de dias ou semanas ausentes.
As semanas parciais e as que têm registros incompatíveis são excluídas.
Semanas inteiramente ausentes permanecem representadas pelas lacunas do
catálogo. Os avisos de imageamento são visíveis na tabela e a ausência de um
aviso não comprova cobertura. A semana de aviso preserva a contagem registrada.

A matriz diária compara as mesmas datas nas três referências já utilizadas
no Dia 7. O conjunto inclui cada data que superou o limiar em pelo menos uma
janela. A coluna mostra o escore arredondado para apresentação e indica
explicitamente quando a janela destacou o dia ou quando o cálculo não foi
possível. A classificação usa precisão integral. Ao escolher uma data o
atlas abre seu mês e mantém a janela atual se ela destaca a data, ou seleciona
a primeira janela que a destaca. O gráfico diário preserva a série.

| Recorte estadual completo | Resultado |
| --- | ---: |
| Dias publicados | 487 |
| Dias avaliáveis nas três janelas | 180 |
| Destacados em pelo menos uma janela | 32 |
| Destacados nas três janelas | 9 |
| Avaliáveis nas três, mas destacados em uma ou duas | 12 |
| Destacados com pelo menos uma janela sem escore | 11 |
| Semanas completas no recorte | 69 |
| Registros nas semanas completas | 13.257 |
| Semanas completas com aviso listado | 3 |

Os 40 registros restantes estão nas duas semanas parciais das extremidades
do catálogo. A tabela de sensibilidade ordena primeiro pela quantidade de
janelas com destaque, depois pela contagem diária e data. É uma ordenação
de investigação, sem probabilidade, calibração de risco ou validação
independente. As janelas compartilham dados. Uma data destacada em apenas
uma janela pode continuar útil para inspeção. A seleção por município
mantém a mesma metodologia.

### Fundamentação

- A [FAQ do Programa Queimadas/INPE](https://data.inpe.br/queimadas/portal/faq/),
  na questão sobre comparação diária, recomenda agregações semanais ou
  mensais para reduzir o efeito das oscilações de visibilidade e operação.
  Por isso o contexto semanal vem antes da sensibilidade diária, que
  permanece uma triagem de registros, sem alegações sobre aumento real do fogo.
- O [NIST, Detection of Outliers](https://itl.nist.gov/div898/handbook/eda/section3/eda35h.htm)
  descreve o escore modificado com mediana e MAD. O limiar 3,5, a escolha
  unilateral e as janelas retrospectivas continuam os parâmetros do Dia 7.
  Não foram ajustados em busca de mais candidatos.
- O trabalho [Same data, different analysts: variation in effect sizes due
  to analytical decisions in ecology and evolutionary biology](https://pmc.ncbi.nlm.nih.gov/articles/PMC11804095/)
  (2025) motiva tornar visíveis as consequências de escolhas analíticas.
  O painel aplica uma comparação restrita de três especificações e não
  afirma reproduzir o protocolo desse artigo.
- As [orientações de tabelas acessíveis da WAI/W3C](https://www.w3.org/WAI/tutorials/tables/)
  fundamentam o uso de cabeçalhos, legendas, controles de teclado, texto
  explícito para as categorias e tabelas com rolagem em telas pequenas.

## Divergências territoriais e distância às divisas

O novo painel agrega os pares direcionados já preservados no diagnóstico:
município original informado pelo INPE e município da malha IBGE 2025 que
contém a coordenada. Não transfere contagens. Para o recorte estadual, os
totais são 13.175 correspondências, 121 divergências e 1 registro não
comparável, somando 13.297. A seleção de um município restringe os pares
àqueles que envolvem seu código. Entradas e saídas referem-se à atribuição
municipal, não a movimento de fogo. Não representam necessariamente o saldo
integral de município, pois há registros sem comparação válida.

| Distância planar acumulada | Até o raio | Acima do raio |
| ---: | ---: | ---: |
| 250 m | 34 | 87 |
| 500 m | 41 | 80 |
| 1.000 m | 62 | 59 |
| 2.000 m | 82 | 39 |
| 3.000 m | 99 | 22 |

O denominador é o total das 121 divergências no período completo. A
distância é à divisa mais próxima de qualquer limite municipal, em EPSG:5880.
Ela não equivale a erro de localização, erro de classificação ou distância
até o município informado. Os raios são cenários exploratórios e não
limites probabilísticos. O elemento medidor representa a proporção exata,
com os totais ao lado. O raio selecionado fica na URL. Sem distâncias de
todos os meses selecionados o medidor fica indisponível, e a lista de pares
continua consultável se o diagnóstico estiver íntegro. Não existem
distâncias desagregadas por município neste catálogo.

A [FAQ do INPE](https://data.inpe.br/queimadas/portal/faq/) e a
[documentação da Malha Municipal Digital do IBGE](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html)
apontam limitações de produto, escala e interpretação. O material da
[NASA sobre pixels ativos do MODIS](https://science.nasa.gov/earth/earth-observatory/fires-in-central-africa-12521/)
exemplifica que a coordenada de detecção não define a posição exata do
fogo dentro de um pixel. O produto NASA é uma referência sobre o sensor;
não pressupomos equivalência entre algoritmos ou arquivos de NASA e INPE.
Nem a geometria de apresentação nem o ponto de detecção são verdade de campo.

A checagem offline rejeita categorias de comparação desconhecidas, pares
repetidos e somas de saídas e entradas que excedem os totais de origem e
destino. O navegador também valida o recorte observacional, diagnósticos
únicos e completos, forma e somas de pares e raios. Há testes com hashes
recalculados após adulterações. Os testes não substituem validação da fonte
ou da geometria original.

## Procedência, verificação e operação

O [arquivo de evidências](evidencias/dia8.json) registra a comparação dos
dias, semanas e pares. A verificação em Python usa os CSVs diários
exportados, frações exatas para o limiar e os diagnósticos já publicados.
Os testes Node comparam data por data e conferem os 62 municípios. A
publicação continua offline, sem dependência nova no navegador, sem
conexões externas e com CSP por hash. As fontes do Dia 7 foram congeladas
como template histórico e o verificador reproduz seu HTML e cabeçalhos
byte a byte. O Dia 6 e o Dia 5 continuam aceitos. O código do Worker e
os contratos HTTP permanecem inalterados.

Na raiz do repositório, usando o ambiente Python do projeto:

```bash
export PYTHONPATH=src
ruff check .
python -m unittest discover -s testes -p 'test_*.py' -v
npm run lint
npm test
node --test --test-isolation=none testes/*.test.mjs
python scripts/conferir_sinais.py | diff -u docs/evidencias/dia7.json -
python scripts/conferir_investigacao.py | diff -u docs/evidencias/dia8.json -
python -m rastro auditar site
python scripts/verificar_navegador.py
python scripts/verificar_mapa_navegador.py
python -m rastro geo verificar mapa site
```

Na revisão local, os 47 testes Node passaram e os testes Python tiveram 226
sucessos e 14 saltos do extra geo (240 testes ao todo). Para a suíte Python,
o ambiente isolado exigiu um ajuste temporário externo ao repositório no
polling do seletor de eventos; a execução padrão fica a cargo do CI. Ruff,
ESLint, a comparação das duas evidências e a auditoria dos 119 arquivos
públicos passaram. O catálogo e o manifesto de mapa mantiveram os hashes do
Dia 7. O Chromium local foi bloqueado pela política de isolamento do ambiente.

O CI inclui a conferência independente adicional e exercita as novas
interações em celular e desktop. A instalação de Chromium e do extra geo
continua como nos trabalhos existentes. Sem acesso ao Chromium nesta
preparação, a simulação DOM e testes estruturais não equivalem a inspeção
real de layout, teclado ou acessibilidade.

## Próximas etapas propostas

Validar os painéis em navegador real e revisar avisos do INPE na próxima
atualização mensal. Priorizar uma experiência óptica com cenas reais e
metadados de aquisição/calibração verificáveis, máscaras e inspeção
independente em diferentes coberturas vegetais. A rotina sintética de
NBR/dNBR permanece separada em `rastro.optica`. O Dia 8 não baixa cenas,
não rotula queimadas, não treina modelo e não introduz uma previsão. Comparar
conclusões depois da validação de dados e registrar os limites de transferência
para cada território.

## Correção de compatibilidade geo

O CI do commit c57e8f2 aprovou o job principal (inclusive Chromium) e acusou
uma falha na publicação de fixture do job geo. O produtor já reconhecia
sete categorias de comparação, mas a nova validação aceitava somente três.
A correção reconhece todas as sete categorias originais, conserva a rejeição
de categorias desconhecidas e conta as cinco sem comparação territorial válida
separadamente de correspondências e divergências. O recorte histórico e as
evidências permanecem inalterados. Testes de regressão verificam o agregado
com categorias raras também sem depender das bibliotecas geo. A nova execução
do job geo continua necessária antes de publicar.
