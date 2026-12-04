"""Gera os graficos e reescreve a secao de dados do README.

Uso:
    python scripts/publicar.py

Le dados/historico.csv, desenha img/evolucao_nacional.png e img/por_estado.png,
e troca o trecho do README entre os marcadores INICIO_MONITOR e FIM_MONITOR.
"""

from datetime import date
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

RAIZ = Path(__file__).resolve().parent.parent
HISTORICO = RAIZ / "dados" / "historico.csv"
README = RAIZ / "README.md"
OUT = RAIZ / "img"

INICIO = "<!-- INICIO_MONITOR -->"
FIM = "<!-- FIM_MONITOR -->"

AZUL, LARANJA = "#257de0", "#f47230"
TXT, TXT2, GRID = "#191919", "#666666", "#e8e8e8"

plt.rcParams.update({
    "font.size": 11,
    "figure.facecolor": "#ffffff", "axes.facecolor": "#ffffff",
    "text.color": TXT, "xtick.color": TXT2, "ytick.color": TXT2,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.edgecolor": "#cccccc",
    "xtick.bottom": False, "ytick.left": False,
})

reais = FuncFormatter(lambda v, p: f"R$ {v:.2f}".replace(".", ","))


def media_nacional(historico: pd.DataFrame) -> pd.DataFrame:
    """Media por semana ponderada pelo numero de postos de cada estado.

    Media simples das 27 medias estaduais daria o mesmo peso ao Acre e a
    Sao Paulo, e o Brasil nao e assim.
    """
    historico = historico.copy()
    historico["soma"] = historico["preco_medio"] * historico["postos"]
    agrupado = historico.groupby("inicio_semana").agg(
        soma=("soma", "sum"), postos=("postos", "sum"), estados=("uf", "nunique")
    )
    agrupado["preco_medio"] = (agrupado["soma"] / agrupado["postos"]).round(3)
    return agrupado.reset_index()[["inicio_semana", "preco_medio", "postos", "estados"]]


def grafico_evolucao(nacional: pd.DataFrame) -> None:
    semanas = nacional["inicio_semana"].tolist()
    precos = nacional["preco_medio"].tolist()

    fig, ax = plt.subplots(figsize=(11, 4.2))
    fig.suptitle("Preço médio da gasolina no Brasil, semana a semana",
                 fontsize=14.5, fontweight="bold", x=0.035, ha="left", y=0.99)
    fig.text(0.035, 0.875,
             "Média ponderada pelo número de postos pesquisados pela ANP",
             fontsize=10, color=TXT2, ha="left")

    ax.plot(semanas, precos, color=AZUL, lw=2)
    ax.fill_between(range(len(semanas)), precos, min(precos) - 0.05,
                    color=AZUL, alpha=0.08)

    # marca so o primeiro e o ultimo ponto, que sao os que o leitor compara
    for posicao, cor in ((0, TXT2), (len(semanas) - 1, TXT)):
        ax.plot(posicao, precos[posicao], "o", ms=6, color=AZUL,
                mec="#ffffff", mew=1.5)
        ax.annotate(f"R$ {precos[posicao]:.2f}".replace(".", ","),
                    (posicao, precos[posicao]), textcoords="offset points",
                    xytext=(0, 12), ha="center", fontweight="bold", color=cor)

    ax.set_ylim(min(precos) - 0.05, max(precos) + 0.12)
    ax.yaxis.set_major_formatter(reais)
    ax.yaxis.grid(True, color=GRID, lw=1)
    ax.set_axisbelow(True)

    # um rotulo a cada 4 semanas, senao o eixo vira borrao
    passo = max(1, len(semanas) // 12)
    marcas = list(range(0, len(semanas), passo))
    ax.set_xticks(marcas)
    ax.set_xticklabels([semanas[i][8:10] + "/" + semanas[i][5:7] for i in marcas],
                       fontsize=9)
    fig.tight_layout(rect=[0.01, 0, 0.99, 0.845])
    fig.savefig(OUT / "evolucao_nacional.png", dpi=110)
    plt.close(fig)


def grafico_por_estado(semana: pd.DataFrame, data: str, nacional: float) -> None:
    """Ponto na media de cada estado, linha ligando o posto mais barato ao mais caro.

    Barra comecando em zero seria o certo para contagem, mas aqui esconderia a
    diferenca: entre R$ 6,05 e R$ 7,45 a barra quase nao muda de tamanho. Com
    ponto e faixa, o eixo pode comecar perto do menor preco, e de quebra a
    largura da faixa mostra o quanto vale pesquisar posto dentro do estado.
    """
    semana = semana.sort_values("preco_medio")
    ufs = semana["uf"].tolist()
    medias = semana["preco_medio"].tolist()
    minimos = semana["preco_min"].tolist()
    maximos = semana["preco_max"].tolist()
    cores = [LARANJA if p >= nacional else AZUL for p in medias]

    altura = 0.30 * len(ufs) + 1.8
    fig, ax = plt.subplots(figsize=(9.5, altura))
    fig.suptitle(f"Onde a gasolina está mais cara, semana de {data[8:10]}/{data[5:7]}",
                 fontsize=14.5, fontweight="bold", x=0.02, ha="left", y=0.985)
    fig.text(0.02, 1 - 1.05 / altura,
             "Ponto: preço médio do estado. Linha: do posto mais barato ao mais caro",
             fontsize=10, color=TXT2, ha="left")

    ax.axvline(nacional, color="#bbbbbb", lw=1, ls=(0, (4, 3)), zorder=1)
    ax.text(nacional, len(ufs) - 0.3, f"média nacional {nacional:.2f}".replace(".", ","),
            fontsize=9.5, color=TXT2, ha="center")

    for posicao, (minimo, maximo, media, cor) in enumerate(
        zip(minimos, maximos, medias, cores)
    ):
        ax.plot([minimo, maximo], [posicao, posicao], color=cor, lw=1.6,
                alpha=0.35, solid_capstyle="round", zorder=2)
        ax.plot(media, posicao, "o", ms=8, color=cor, mec="#ffffff", mew=1.4,
                zorder=3)
        ax.text(maximo + 0.08, posicao, f"{media:.2f}".replace(".", ","),
                va="center", fontsize=9.5, color=TXT)

    ax.set_yticks(range(len(ufs)))
    ax.set_yticklabels(ufs, fontsize=9.5, color=TXT)
    ax.set_ylim(-0.8, len(ufs) + 0.2)
    ax.set_xlim(min(minimos) - 0.15, max(maximos) + 0.45)
    ax.xaxis.set_major_formatter(reais)
    ax.xaxis.grid(True, color=GRID, lw=1)
    ax.set_axisbelow(True)
    fig.tight_layout(rect=[0, 0, 1, 1 - 1.5 / altura])
    fig.savefig(OUT / "por_estado.png", dpi=110)
    plt.close(fig)


def tabela_markdown(semana: pd.DataFrame, anterior: pd.DataFrame | None) -> str:
    """Top 5 e bottom 5 da ultima semana, com a variacao contra a anterior."""
    if anterior is not None:
        base = dict(zip(anterior["uf"], anterior["preco_medio"]))
    else:
        base = {}

    def linha(registro) -> str:
        antes = base.get(registro.uf)
        if antes:
            variacao = 100 * (registro.preco_medio - antes) / antes
            sinal = "+" if variacao > 0 else ""
            texto = f"{sinal}{variacao:.1f}%".replace(".", ",")
        else:
            texto = "n/d"
        preco = f"R$ {registro.preco_medio:.2f}".replace(".", ",")
        return f"| {registro.uf} | {preco} | {texto} | {registro.postos} |"

    ordenada = semana.sort_values("preco_medio", ascending=False)
    cabecalho = ["| Estado | Preço médio | Variação na semana | Postos |",
                 "| --- | ---: | ---: | ---: |"]
    caros = [linha(r) for r in ordenada.head(5).itertuples()]
    baratos = [linha(r) for r in ordenada.tail(5).itertuples()]
    return "\n".join(cabecalho + caros + ["| ... | | | |"] + baratos)


def atualizar_readme(conteudo: str) -> None:
    texto = README.read_text(encoding="utf-8")
    if INICIO not in texto or FIM not in texto:
        raise RuntimeError(f"faltam os marcadores {INICIO} e {FIM} no README")
    antes = texto.split(INICIO)[0]
    depois = texto.split(FIM)[1]
    README.write_text(f"{antes}{INICIO}\n{conteudo}\n{FIM}{depois}", encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    historico = pd.read_csv(HISTORICO, dtype={"inicio_semana": str})

    nacional = media_nacional(historico)
    ultima = nacional.iloc[-1]
    data = ultima["inicio_semana"]

    semana = historico[historico["inicio_semana"] == data]
    semanas = sorted(historico["inicio_semana"].unique())
    anterior = (historico[historico["inicio_semana"] == semanas[-2]]
                if len(semanas) > 1 else None)

    grafico_evolucao(nacional)
    grafico_por_estado(semana, data, float(ultima['preco_medio']))

    if anterior is not None:
        antes = nacional.iloc[-2]["preco_medio"]
        delta = 100 * (ultima["preco_medio"] - antes) / antes
        frase_variacao = (
            f"{'alta' if delta > 0 else 'queda'} de "
            f"{abs(delta):.2f}%".replace(".", ",") + " em relação à semana anterior"
        )
    else:
        frase_variacao = "primeira semana do histórico"

    preco = f"R$ {ultima['preco_medio']:.2f}".replace(".", ",")
    caro = semana.loc[semana["preco_medio"].idxmax()]
    barato = semana.loc[semana["preco_medio"].idxmin()]

    # a ANP publica os arquivos por mes e com atraso, entao o dado mais recente
    # costuma estar algumas semanas atras: dizer isso evita parecer desatualizado
    hoje = date.today()
    atraso = (hoje - date.fromisoformat(data)).days // 7
    if atraso <= 1:
        nota_atraso = ""
    else:
        nota_atraso = (
            f"\n> Esta é a semana mais recente publicada pela ANP, {atraso} semanas atrás. "
            f"A pesquisa é semanal, mas os arquivos saem por mês e com defasagem. "
            f"Verificado em {hoje.strftime('%d/%m/%Y')}.\n"
        )

    postos = f"{int(ultima['postos']):,}".replace(",", ".")  # milhar com ponto
    reais_caro = f"R$ {caro['preco_medio']:.2f}".replace(".", ",")
    reais_barato = f"R$ {barato['preco_medio']:.2f}".replace(".", ",")
    diferenca = 100 * (caro["preco_medio"] / barato["preco_medio"] - 1)

    conteudo = f"""
**Semana de {data[8:10]}/{data[5:7]}/{data[:4]}** · {postos} postos pesquisados em {int(ultima['estados'])} estados
{nota_atraso}
| | |
|---|---|
| Preço médio nacional | **{preco}** ({frase_variacao}) |
| Estado mais caro | {caro['uf']}, {reais_caro} |
| Estado mais barato | {barato['uf']}, {reais_barato} |
| Diferença entre eles | {diferenca:.0f}% |

![Evolução do preço médio](img/evolucao_nacional.png)

{tabela_markdown(semana, anterior)}

![Preço por estado](img/por_estado.png)
"""
    atualizar_readme(conteudo.strip())
    print(f"README e graficos atualizados para a semana de {data}")


if __name__ == "__main__":
    main()
