# Dia 9 — Leitura óptica no sul do Amazonas

O experimento mede mudança espectral em três janelas da quadrícula 20MMS.
O portal principal ganhou um ícone PNG incorporado. O catálogo do INPE,
as geometrias, a API e os cadernos continuam iguais. O tema foi preparado
como protótipo separado para avaliação.

## Como reproduzir

Na raiz do repositório, com Python 3.12, uv e curl, execute os comandos
abaixo. O primeiro processamento baixa seis GeoTIFFs, cerca de 190 MB.
A opção de matrizes exige um diretório de destino novo.

```sh
pasta=$(mktemp -d)
PYTHONPATH=src uv run --no-project --python 3.12 --with rasterio==1.5.2 --with numpy==2.5.5 python scripts/conferir_optica.py "$pasta/cenas" --baixar --matrizes "$pasta/matrizes" > "$pasta/resumo.json"
diff -u docs/evidencias/dia9.json "$pasta/resumo.json"
```

Reutilize a pasta de cenas sem a opção de download para trabalhar offline.
As matrizes contêm valores por linha, do noroeste para o sudeste, com
`null` nas posições excluídas. Os índices de colunas e linhas começam em zero.

## Dados e decisões

Os metadados fixados em [cenas_dia9.json](evidencias/cenas_dia9.json)
identificam os dois itens STAC, as URLs e os SHA-256 dos seis arquivos.
Usamos Sentinel-2B em 27/08 e Sentinel-2C em 21/09 de 2025. A coleção
Earth Search `sentinel-2-c1-l2a` informa escala 0,0001 e deslocamento
−0,1 nas duas bandas. O leitor é específico para estes itens.
Não aplique a calibração novamente a produtos harmonizados.

Conferimos hashes antes de abrir os arquivos. Exigimos EPSG 32720,
mesma origem, pixels de 20 m, mesma orientação, dimensões e tipos.
O algoritmo usa B8A e B12, com NBR = (B8A − B12) / (B8A + B12).
dNBR é o NBR inicial menos o final. Somente as classes SCL 4 e 5,
vegetação e superfície sem vegetação, entram em cada passagem.
Excluímos dados ausentes, reflectâncias fora de [0, 1] e soma zero.
As janelas têm 256 × 256 pixels, linha 1416 e colunas 4672, 3904 e
3136. O espaçamento fixo de 15,36 km permite observar diferenças
entre recortes. A amostragem é exploratória e não representa o Amazonas.

| Recorte | Pares válidos | Fração | Mediana do dNBR |
| --- | ---: | ---: | ---: |
| Leste | 59.831 | 91,29% | −0,0368 |
| Central | 64.246 | 98,03% | +0,0092 |
| Oeste | 62.153 | 94,84% | +0,0051 |

[Resultados completos](evidencias/dia9.json). Conferência adicional por
operações vetorizadas em NumPy com as duas bandas calibradas separadamente,
comparação de todos os pixels e respectivas máscaras.

## Limites

As imagens mostram índices espectrais em falsa cor. A máscara pode omitir
superfícies escuras e deixar contaminantes. Variações de umidade, manejo,
sazonalidade e alinhamento residual podem mudar o sinal. Ainda faltam
referência independente, amostras de controle e validação por cobertura
do solo para avaliar cicatrizes. O experimento não estima área queimada,
severidade ou causa e não altera as contagens de detecções.

Contém dados Sentinel do Copernicus modificados (2025), via Earth Search.
Consulte [Copernicus, produtos Sentinel-2](https://sentiwiki.copernicus.eu/web/s2-products),
[coleção STAC](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a)
e [glossário do USGS](https://burnseverity.cr.usgs.gov/glossary).

## Proposta visual para avaliação

A prévia autônoma organiza atlas, recorrência, laboratório e dados.
Ao integrar, preservar os filtros avançados, a auditoria e a navegação
por teclado do portal existente. Manter a prévia separada até aprovação.
A integração proposta altera os arquivos abaixo.

- `src/rastro/frontend/painel.html`, `painel.css` e `painel.js` para
  disposição, legendas, controles, tabelas e movimento reduzido.
- `src/rastro/frontend/laboratorio.js` e `scripts/gerar_recortes.py` para
  visualizar as três janelas sem baixar os GeoTIFFs no navegador.
- `src/rastro/portal.py` e `src/rastro/geo/conferencia.py` para preservar
  a versão anterior e verificar o pacote regenerado.
- `scripts/verificar_navegador.py` e `testes/painel.test.mjs` para testar
  teclado, larguras pequenas, avisos, cópia e reprodução.
- `site/index.html` e `site/_headers` regenerados com os novos hashes.
