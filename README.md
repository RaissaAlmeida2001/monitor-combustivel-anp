# Monitor de preços de combustível da ANP

Este repositório se atualiza sozinho. Todo sábado de manhã um robô verifica se a ANP publicou dados novos de preço de combustível, recalcula os indicadores, redesenha os gráficos e reescreve a seção abaixo. Nenhuma execução manual.

**Stack:** Python (pandas, requests, matplotlib) · GitHub Actions · dados abertos da ANP

---

<!-- INICIO_MONITOR -->
**Semana de 30/11/2026** · 2.161 postos pesquisados em 27 estados

> Esta é a semana mais recente publicada pela ANP, 3 semanas atrás. A pesquisa é semanal, mas os arquivos saem por mês e com defasagem. Verificado em 26/12/2026.

| | |
|---|---|
| Preço médio nacional | **R$ 6,50** (queda de 0,05% em relação à semana anterior) |
| Estado mais caro | RR, R$ 7,57 |
| Estado mais barato | RS, R$ 6,14 |
| Diferença entre eles | 23% |

![Evolução do preço médio](img/evolucao_nacional.png)

| Estado | Preço médio | Variação na semana | Postos |
| --- | ---: | ---: | ---: |
| RR | R$ 7,57 | 0,0% | 9 |
| RO | R$ 7,37 | -0,5% | 38 |
| AC | R$ 7,10 | -4,0% | 4 |
| AM | R$ 6,89 | -3,2% | 28 |
| TO | R$ 6,85 | +0,8% | 20 |
| ... | | | |
| DF | R$ 6,28 | -3,3% | 5 |
| PB | R$ 6,26 | -0,2% | 50 |
| MA | R$ 6,21 | -4,2% | 43 |
| RN | R$ 6,17 | -2,5% | 10 |
| RS | R$ 6,14 | -0,9% | 127 |

![Preço por estado](img/por_estado.png)
<!-- FIM_MONITOR -->

---

## Como funciona

```
GitHub Actions (sábado, 9h)
  │
  ├── coletar.py
  │     1. abre a pasta do ano no site da ANP, percorrendo a paginação
  │     2. descobre quais arquivos são os dos últimos 3 meses
  │     3. baixa os CSVs, converte preço e data, filtra gasolina comum
  │     4. agrega por semana e estado
  │     5. atualiza dados/historico.csv sem duplicar semana
  │
  ├── publicar.py
  │     6. desenha os dois gráficos
  │     7. reescreve o trecho do README entre os marcadores
  │
  └── commit e push automáticos
```

O histórico fica versionado em `dados/historico.csv`. Como o Git guarda cada versão, o próprio log do repositório vira a série temporal: dá para ver o que o monitor sabia em qualquer semana passada.

## A parte difícil: a ANP não publica com nome padronizado

Os arquivos mensais de 2026, como estão publicados no site:

```
01-dados-abertos-precos-gasolina-etanol.csv
02-cados-abertos-preco-gasolina-etanol.csv             <- "cados", e "preco" no singular
03-dados-abertos-precos-gasolina-etanol.csv
04-dados-abertos-precos-gasolina-etanol                <- sem extensão
05-dados-abertos-precos-gasolina-etanol.csv
06-dados-abertos-precos-2026-06-gasolina-etanol.csv    <- com ano e mês no meio
07-dados-abertos-precos-gasolina-etanol.csv
08-Dados Abertos - Preços 2026.08 - Gasolina Etanol.csv <- espaços, acentos, maiúsculas
09-dados-abertos-precos-2026-09-gasolina-etanol.csv
10-gasolina-etanol.csv                                 <- só o essencial
```

Dez arquivos, seis padrões de nome diferentes. Um script que montasse a URL por fórmula (`f"{mes:02d}-dados-abertos-precos-gasolina-etanol.csv"`) funcionaria em janeiro e quebraria em fevereiro.

A solução aqui é não adivinhar: o script abre a pasta do ano, lê a lista de arquivos e procura o que começa com o número do mês e contém `gasolina` e `etanol`, comparando os nomes sem acento, sem pontuação e em minúsculas. Qualquer que seja a próxima variação de grafia, continua achando.

```python
def normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())
```

### A segunda armadilha: a listagem é paginada

A pasta do ano mostra 20 itens por página, e cada mês publica três arquivos (gasolina, diesel e GLP). O ano inteiro não cabe numa página só, e quem lê apenas a primeira enxerga até julho e conclui, errado, que não há dado novo.

O script percorre as páginas (`?b_start:int=20`, `40`, ...) e para quando uma delas não traz nenhum link novo. Sem limite fixo de páginas chutado no código, e sem requisição a mais.

Esse defeito é traiçoeiro justamente porque não dá erro: o pipeline roda, fica verde e entrega dado velho em silêncio.

### A terceira armadilha: "não tem nada novo" não é erro

Duas decisões que só aparecem quando o pipeline passa a rodar sozinho:

**O robô olha três meses, não um.** A ANP publica com atraso: em dezembro, o arquivo de novembro pode ainda não existir. Um script que buscasse só o mês corrente nunca voltaria para pegar novembro quando ele saísse, porque na semana seguinte já estaria procurando dezembro. Por isso a coleta cobre o mês atual e os dois anteriores, e a atualização idempotente do histórico cuida da repetição.

**Fonte sem dado novo termina em sucesso.** A primeira versão saía com código de erro quando não encontrava arquivo, e o resultado era um X vermelho toda semana em que a ANP não publicasse nada, que é a maioria das semanas. Erro é não conseguir acessar a fonte; a fonte não ter novidade é o dia normal de um monitor. O script separa os dois casos, e só o primeiro derruba a execução.

## Decisões de tratamento

- **Só `GASOLINA`**, sem a aditivada. São produtos com preço diferente, e misturar os dois inflaria a média de forma inconsistente entre estados, porque a proporção de postos que vendem aditivada varia
- **Preço com vírgula decimal** (`6,29`) é convertido explicitamente. Lido direto, viraria texto, e a média falharia em silêncio
- **Data em `DD/MM/AAAA`** é convertida com formato explícito. Sem isso, o pandas tenta adivinhar e inverte dia e mês nos dias até 12
- **A semana é a da segunda-feira da coleta**, não a data de publicação. Assim o rótulo não muda se a ANP atrasar a divulgação
- **A média nacional é ponderada pelo número de postos.** Média simples das 27 médias estaduais daria a Roraima o mesmo peso de São Paulo
- **A atualização é idempotente**: rodar o mesmo mês duas vezes recalcula as semanas, não duplica linhas

## Limitações

- **A pesquisa é semanal, a publicação não.** A ANP coleta preços toda semana, mas disponibiliza os dados em arquivos mensais, publicados com algumas semanas de defasagem. O monitor verifica toda semana e informa a data do dado mais recente; entre uma publicação e outra, o número fica o mesmo de propósito
- A ANP pesquisa uma amostra de postos, não todos. Estados com poucos postos pesquisados têm média mais instável, e é por isso que o número de postos aparece na tabela
- O arquivo mensal é republicado conforme a ANP recebe as coletas, então as semanas mais recentes podem mudar de valor em execuções seguintes. É o comportamento esperado, e o script recalcula o mês inteiro a cada rodada por causa disso
- O monitor acompanha gasolina comum. Etanol, diesel e GNV estão nos mesmos arquivos e caberiam com pouca mudança
- Preço de revenda não é preço de bomba de um posto específico, é o que a pesquisa registrou naquele período

## Como rodar na sua máquina

```bash
pip install -r requirements.txt

python scripts/coletar.py                   # mês corrente e os 2 anteriores
python scripts/coletar.py --tudo            # todos os meses do ano (carga inicial)
python scripts/coletar.py --mes 9 --meses-atras 0   # só setembro

python scripts/publicar.py             # gráficos e README
```

## Estrutura

```
├── .github/workflows/atualizar.yml  # o agendamento semanal
├── scripts/
│   ├── coletar.py                   # descobre, baixa, trata, acumula
│   └── publicar.py                  # gráficos e README
├── dados/historico.csv              # a série, versionada no Git
└── img/
```

---

Fonte: [Levantamento de Preços de Combustíveis](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis), ANP, dados abertos.
