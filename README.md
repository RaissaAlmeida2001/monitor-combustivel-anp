# Atraso de entrega no e-commerce: quanto custa e onde ele nasce

Análise em SQL de 96.470 pedidos entregues pelo marketplace Olist entre setembro de 2016 e outubro de 2018, para responder uma pergunta de operação: quando o pedido chega depois da data prometida, o que exatamente acontece, e onde a empresa deve agir.

![Nota média e proporção de avaliações 1 ou 2 estrelas por faixa de atraso](img/01_nota_por_faixa_de_atraso.png)

**Stack:** SQL (DuckDB, portável para PostgreSQL e SQL Server) · Python para os gráficos

---

## Resposta em 30 segundos

**1. Não existe atraso pequeno.** Um único dia de atraso derruba a nota média de 4,03 para 3,29 e mais que dobra a proporção de avaliações 1 ou 2 estrelas, de 12,4% para 32,1%. Passando de sete dias, 79,3% dos clientes dão nota 1 ou 2. *Decisão que isso sustenta: tratar atraso como falha binária no alerta operacional, sem faixa de tolerância, porque o estrago acontece já no primeiro dia.*

**2. O atraso não nasce no vendedor, nasce no transporte.** Comparando pedido atrasado com pedido no prazo, o tempo de postagem do vendedor sobe 2,9 dias e o tempo em trânsito sobe 20,0 dias. Ou seja, 87% do excesso está na etapa de transporte. *Decisão que isso sustenta: cobrar SLA de postagem do vendedor resolveria no máximo 13% do problema; o ganho está na malha logística.*

**3. O problema é concentrado, então a ação pode ser cirúrgica.** 100 vendedores (3,4% da base) respondem por 50,5% dos pedidos atrasados, e São Paulo e Rio de Janeiro concentram 50,8% do atraso do país, por motivos opostos: SP por volume, RJ por taxa. *Decisão que isso sustenta: uma lista de 100 vendedores e uma rota prioritária resolvem metade do problema, sem programa corporativo de qualidade.*

Tamanho do problema: 6.534 pedidos atrasados (6,8% do total), R$ 1.150.892 em receita exposta, 7,5% do faturamento do período.

---

## Os dados

| | |
|---|---|
| Fonte | [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (Kaggle) |
| Baixado em | 02/12/2026 |
| O que é | Dados reais e anonimizados de um marketplace brasileiro |
| Período | setembro/2016 a outubro/2018 |
| Volume | 99.441 pedidos, 99.224 avaliações, 8 tabelas relacionadas, 3.095 vendedores |
| Por que este | É dado real de operação brasileira, com as datas de cada etapa logística (compra, aprovação, postagem, entrega, prazo prometido). Isso permite medir responsabilidade por etapa, e não só o resultado final |

Registro a data de download e a contagem de avaliações porque circulam cópias deste dataset com números diferentes na tabela de avaliações. As tabelas de pedidos e clientes são idênticas entre elas, mas os cortes por nota mudam conforme a versão.

## Como montei a base analítica

Cinco decisões de tratamento, todas comentadas em [`sql/01_base_analitica.sql`](sql/01_base_analitica.sql):

- **Só pedidos entregues.** Pedido cancelado ou em trânsito não tem data de entrega e não responde a pergunta. Isso deixa 96.478 dos 99.441 pedidos.
- **8 pedidos marcados como entregues não têm data de entrega.** Descartados, porque sem a data não existe atraso para calcular. Base final: 96.470.
- **A tabela de avaliações tem 99.224 linhas para 98.673 pedidos.** Existe pedido com até três avaliações. Mantive a mais recente de cada pedido, para a base ficar com uma linha por pedido e não inflar as médias.
- **`customer_id` não é a pessoa, é o pedido.** São 99.441 `customer_id` para 96.096 `customer_unique_id`. Quem usa o campo errado conclui que nenhum cliente comprou duas vezes, e a análise de recompra vira zero.
- **Desempate explícito na ordenação.** 290 clientes têm duas compras no mesmo instante. Sem `ORDER BY compra, order_id`, a consulta devolve resultado diferente a cada execução e a taxa de recompra oscila. Reprodutibilidade aqui custa uma linha de código.

O tempo total de entrega foi quebrado em duas etapas, aprovação até postagem (vendedor) e postagem até entrega (transporte). Sem essa quebra o atraso vira um número só, e a análise não aponta ação nenhuma.

---

## Achado 1: o estrago acontece no primeiro dia de atraso

| Faixa | Pedidos | % | Nota média | Nota 1 ou 2 |
|---|---:|---:|---:|---:|
| Adiantado | 88.644 | 91,9% | 4,29 | 9,2% |
| No dia prometido | 1.292 | 1,3% | 4,03 | 12,4% |
| 1 a 3 dias de atraso | 1.870 | 1,9% | 3,29 | 32,1% |
| 4 a 7 dias | 1.802 | 1,9% | 2,10 | 67,6% |
| Mais de 7 dias | 2.862 | 3,0% | 1,70 | 79,3% |

A queda não é proporcional ao tamanho do atraso: a maior perda isolada acontece entre entregar no prazo e atrasar um dia. Depois disso o cliente já está insatisfeito, e atrasar mais só aprofunda.

Um detalhe que apareceu no caminho: 91,9% dos pedidos chegam adiantados, com folga mediana de **12 dias** em relação ao prazo prometido. A promessa feita ao cliente é bastante conservadora. Isso protege a nota, mas provavelmente custa conversão, e sugere uma segunda análise: encurtar o prazo prometido nas rotas que hoje entregam com 12 dias de folga, mantendo a folga onde o atraso se concentra.

## Achado 2: o gargalo está no transporte, não na postagem

![Decomposição do tempo de entrega entre postagem e transporte](img/02_onde_nasce_o_atraso.png)

| | Aprovação até postagem | Postagem até entrega | Total |
|---|---:|---:|---:|
| Pedidos no prazo | 2,5 dias | 7,9 dias | 10,4 dias |
| Pedidos atrasados | 5,4 dias | 27,9 dias | 33,3 dias |
| **Diferença** | **+2,9 dias** | **+20,0 dias** | +22,9 dias |

O palpite natural é que o pedido atrasa porque o vendedor demorou a postar. Os dados dizem o contrário: o vendedor contribui com 2,9 dias do excesso e o trânsito com 20,0. Qualquer iniciativa de SLA de postagem teria teto de 13% do problema.

Uma pista coerente com isso: pedidos atrasados têm ticket médio maior (R$ 176,14 contra R$ 158,64), o que sugere item mais volumoso ou mais caro de transportar, de novo apontando para a etapa de frete.

## Achado 3: metade do atraso está em 100 vendedores e em duas rotas

**Por estado do cliente** (estados com pelo menos 500 pedidos):

| Estado | Pedidos | Atrasados | Taxa no estado | % do atraso nacional |
|---|---:|---:|---:|---:|
| SP | 40.494 | 1.820 | 4,5% | 27,9% |
| RJ | 12.350 | 1.495 | 12,1% | 22,9% |
| MG | 11.354 | 519 | 4,6% | 7,9% |
| BA | 3.256 | 396 | 12,2% | 6,1% |

As maiores taxas estão no Maranhão (17,4%), Ceará (13,8%) e Bahia (12,2%), mas com volume baixo. O caso a atacar primeiro é o Rio de Janeiro, que junta as duas coisas: taxa quase três vezes a de São Paulo e o segundo maior volume do país. Taxa alta e problema grande não são a mesma coisa, e separar os dois é o que transforma a tabela em decisão.

**Por vendedor:**

| Grupo | % dos vendedores | % dos pedidos atrasados |
|---|---:|---:|
| Top 10 | 0,34% | 15,7% |
| Top 50 | 1,68% | 38,1% |
| Top 100 | 3,37% | 50,5% |

**Por categoria de produto:** nada. As 22 categorias com pelo menos 1.000 pedidos ficam todas entre 4,3% e 8,1% de atraso, uma faixa de quatro pontos. O achado negativo é útil: elimina a hipótese de "produto difícil de entregar" e reforça que o problema é de rota e de parceiro, não de catálogo.

## Achado 4: o atraso é episódico, não estrutural

![Taxa de atraso mês a mês](img/03_taxa_de_atraso_por_mes.png)

A taxa de atraso vai de 1,2% (junho/2018) a 19,0% (março/2018), com 6,8% no período inteiro. Novembro de 2017, mês de Black Friday, saltou para 12,4% com o maior volume de pedidos até então. O padrão é de capacidade: quando a demanda sobe, a malha não acompanha e o atraso estoura. Isso muda o tipo de solução, de troca de parceiro para planejamento de capacidade em pico.

---

## O que o dado não sustenta

A hipótese inicial incluía perda de recompra. O resultado:

| Primeira compra | Clientes | Voltaram | Taxa de recompra |
|---|---:|---:|---:|
| No prazo | 86.995 | 2.641 | 3,04% |
| Atrasou | 6.355 | 160 | 2,52% |

A diferença é de 0,52 ponto percentual, queda relativa de 17%, e passa em um teste de proporções (z = 2,34, p = 0,019). Mesmo assim **eu não usaria esse número para justificar investimento**, por dois motivos:

1. A base é rasa: só 3% dos clientes do dataset compram uma segunda vez, e o grupo que sofreu atraso tem apenas 160 clientes recorrentes. É pouco para suportar uma projeção financeira.
2. O teste de sanidade falha. Se o atraso reduz recompra porque deixa o cliente insatisfeito, a nota da primeira compra deveria prever recompra. Não prevê: quem deu 1 estrela volta em 2,84% dos casos, quem deu 4 estrelas volta em 2,77% e quem deu 5 volta em 3,12%. A cadeia atraso, insatisfação, abandono não se fecha neste dado.

O caso de negócio honesto aqui se sustenta em satisfação e reputação (nota pública do marketplace, que afeta aquisição), não em perda mensurável de faturamento futuro.

## Limitações

- O dataset vai até outubro de 2018 e representa um único marketplace, logo os percentuais não devem ser lidos como referência de mercado.
- Um pedido com itens de dois vendedores conta para os dois no ranking de vendedores. A soma por vendedor (7.264) é maior que o número de pedidos atrasados (6.534). O ranking serve para atribuir responsabilidade, não para somar volume.
- Não há dado de custo de frete por rota nem de capacidade da transportadora, então a análise aponta onde o problema está, mas não calcula o retorno de cada ação possível.
- Pedidos sem avaliação ficam fora dos cortes de nota, o que pode embutir viés se clientes insatisfeitos avaliarem mais.
- O atraso foi medido contra a data prometida ao cliente. Comparar com a estimativa interna da transportadora daria outra leitura, de execução logística em vez de promessa quebrada.

## Como rodar

```bash
git clone https://github.com/SEU-USUARIO/olist-atraso-entrega.git
cd olist-atraso-entrega
pip install -r requirements.txt
```

Baixe o dataset no [Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) e descompacte os CSVs na pasta `dados/`. Depois:

```bash
python scripts/carregar_dados.py            # monta o banco e a base analítica
python scripts/rodar.py sql/02_analises.sql # roda as análises e salva resultados.md
python scripts/gerar_graficos.py            # regera as imagens de img/
python scripts/teste_recompra.py            # o teste de proporções da recompra
```

As consultas estão em SQL ANSI, com as poucas funções específicas do DuckDB comentadas no cabeçalho dos arquivos, junto do equivalente em PostgreSQL e SQL Server.

## Estrutura

```
├── sql/
│   ├── 00_carga.sql            # CSV para tabela
│   ├── 01_base_analitica.sql   # a view base, com as regras de tratamento
│   └── 02_analises.sql         # uma consulta por pergunta, com resultados comentados
├── scripts/
│   ├── carregar_dados.py       # monta o banco
│   ├── rodar.py                # executa um arquivo .sql inteiro
│   ├── q.py                    # consulta avulsa de uma linha
│   ├── gerar_graficos.py       # gera as imagens do README
│   └── teste_recompra.py       # teste de proporções
└── img/
```

---

Dados: Brazilian E-Commerce Public Dataset by Olist, publicado no Kaggle sob licença CC BY-NC-SA 4.0.
