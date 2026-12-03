# Monitor de preços de combustível da ANP

Este repositório se atualiza sozinho. Toda sexta-feira a ANP publica a pesquisa semanal de preços de combustíveis; todo sábado de manhã um robô busca os dados novos, recalcula os indicadores, redesenha os gráficos e reescreve a seção abaixo. Nenhuma execução manual.

**Stack:** Python (pandas, requests, matplotlib) · GitHub Actions · dados abertos da ANP

---

<!-- INICIO_MONITOR -->
**Semana de 26/10/2026** · 4.560 postos pesquisados em 27 estados

| | |
|---|---|
| Preço médio nacional | **R$ 6,50** (queda de 0,21% em relação à semana anterior) |
| Estado mais caro | RR, R$ 7,57 |
| Estado mais barato | RS, R$ 6,22 |
| Diferença entre eles | 22% |

![Evolução do preço médio](img/evolucao_nacional.png)

| Estado | Preço médio | Variação na semana | Postos |
| --- | ---: | ---: | ---: |
| RR | R$ 7,57 | +0,0% | 15 |
| AC | R$ 7,46 | 0,0% | 15 |
| RO | R$ 7,38 | -0,2% | 63 |
| AM | R$ 7,16 | -1,0% | 54 |
| SE | R$ 6,93 | +0,0% | 38 |
| ... | | | |
| SC | R$ 6,34 | +0,1% | 173 |
| PB | R$ 6,33 | -0,5% | 66 |
| GO | R$ 6,31 | -1,6% | 187 |
| MG | R$ 6,31 | +0,2% | 510 |
| RS | R$ 6,22 | -0,6% | 333 |

![Preço por estado](img/por_estado.png)
<!-- FIM_MONITOR -->

---

## Como funciona

```
GitHub Actions (sábado, 9h)
  │
  ├── coletar.py
  │     1. abre a pasta do ano no site da ANP
  │     2. descobre qual arquivo é o do mês (não adivinha o nome)
  │     3. baixa o CSV, converte preço e data, filtra gasolina comum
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
02-cados-abertos-preco-gasolina-etanol.csv      <- "cados", e "preco" no singular
03-dados-abertos-precos-gasolina-etanol.csv
04-dados-abertos-precos-gasolina-etanol         <- sem extensão
05-dados-abertos-precos-gasolina-etanol.csv
06-Dados Abertos - Preços 2026.06 - Gasolina Etanol.csv   <- espaços e acentos
07-dados-abertos-precos-gasolina-etanol.csv
```

Um script que montasse a URL por fórmula (`f"{mes:02d}-dados-abertos-precos-gasolina-etanol.csv"`) funcionaria em janeiro e quebraria em fevereiro, abril e junho.

A solução aqui é não adivinhar: o script abre a pasta do ano, lê a lista de arquivos e procura o que começa com o número do mês e contém `gasolina` e `etanol`, comparando os nomes sem acento, sem pontuação e em minúsculas. Qualquer que seja a próxima variação de grafia, continua achando.

```python
def normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())
```

## Decisões de tratamento

- **Só `GASOLINA`**, sem a aditivada. São produtos com preço diferente, e misturar os dois inflaria a média de forma inconsistente entre estados, porque a proporção de postos que vendem aditivada varia
- **Preço com vírgula decimal** (`6,29`) é convertido explicitamente. Lido direto, viraria texto, e a média falharia em silêncio
- **Data em `DD/MM/AAAA`** é convertida com formato explícito. Sem isso, o pandas tenta adivinhar e inverte dia e mês nos dias até 12
- **A semana é a da segunda-feira da coleta**, não a data de publicação. Assim o rótulo não muda se a ANP atrasar a divulgação
- **A média nacional é ponderada pelo número de postos.** Média simples das 27 médias estaduais daria a Roraima o mesmo peso de São Paulo
- **A atualização é idempotente**: rodar o mesmo mês duas vezes recalcula as semanas, não duplica linhas

## Limitações

- A ANP pesquisa uma amostra de postos, não todos. Estados com poucos postos pesquisados têm média mais instável, e é por isso que o número de postos aparece na tabela
- O arquivo mensal é republicado conforme a ANP recebe as coletas, então as semanas mais recentes podem mudar de valor em execuções seguintes. É o comportamento esperado, e o script recalcula o mês inteiro a cada rodada por causa disso
- O monitor acompanha gasolina comum. Etanol, diesel e GNV estão nos mesmos arquivos e caberiam com pouca mudança
- Preço de revenda não é preço de bomba de um posto específico, é o que a pesquisa registrou naquele período

## Como rodar na sua máquina

```bash
pip install -r requirements.txt

python scripts/coletar.py              # mês corrente
python scripts/coletar.py --tudo       # todos os meses do ano (carga inicial)
python scripts/coletar.py --ano 2025 --mes 11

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
