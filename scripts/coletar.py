"""Baixa o Levantamento de Precos de Combustiveis da ANP e atualiza o historico.

Uso:
    python scripts/coletar.py                # mes corrente
    python scripts/coletar.py --mes 10       # um mes especifico do ano corrente
    python scripts/coletar.py --tudo         # todos os meses do ano (carga inicial)
"""

import argparse
import re
import sys
import unicodedata
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests

RAIZ = Path(__file__).resolve().parent.parent
HISTORICO = RAIZ / "dados" / "historico.csv"

PASTA_ANP = (
    "https://www.gov.br/anp/pt-br/centrais-de-conteudo/"
    "dados-abertos/arquivos/shpc/dsan"
)
PRODUTO = "GASOLINA"  # exato: nao inclui GASOLINA ADITIVADA
# Um robo bem-comportado se identifica e diz onde encontrar quem o roda.
CABECALHO = {
    "User-Agent": (
        "monitor-combustivel-anp/1.0 "
        "(+https://github.com/RaissaAlmeida2001/monitor-combustivel-anp)"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9",
}


# ---------------------------------------------------------------------------
# Descoberta do arquivo (a parte que lida com os nomes bagunçados da ANP)
# ---------------------------------------------------------------------------
def normalizar(texto: str) -> str:
    """Minusculas, sem acento e sem pontuacao.

    'Dados Abertos - Precos 2026.06 - Gasolina Etanol.csv'
    vira 'dadosabertosprecos202606gasolinaetanolcsv', o que permite comparar
    nomes com grafias diferentes.
    """
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())


def achar_link(html: str, mes: int, url_base: str = "") -> str | None:
    """Procura no HTML da pasta do ano o link do CSV de gasolina e etanol do mes.

    Nao monta a URL por formula: a ANP publica com nomes inconsistentes
    (erro de digitacao, falta de extensao, espacos e acentos), entao o
    arquivo e procurado pelo que o nome tem de estavel: comeca com o numero
    do mes e contem 'gasolina' e 'etanol'.
    """
    candidatos = []
    for href in re.findall(r'href="([^"]+)"', html):
        url = href.strip()
        if url.endswith("/view"):
            url = url[: -len("/view")]
        nome = url.rstrip("/").rsplit("/", 1)[-1]
        chave = normalizar(nome)
        if chave.startswith(f"{mes:02d}") and "gasolina" in chave and "etanol" in chave:
            candidatos.append(urljoin(url_base, url))
    if not candidatos:
        return None
    # pode haver o mesmo arquivo linkado duas vezes na pagina
    return sorted(set(candidatos))[0]


_LISTAGEM_EM_CACHE: dict[int, str] = {}


def baixar_listagem(ano: int, sessao: requests.Session, max_paginas: int = 8) -> str:
    """Junta todas as paginas da listagem da pasta do ano num HTML so.

    O site mostra 20 itens por pagina e esconde o resto atras de "Proximo".
    Como cada mes publica tres arquivos (gasolina, diesel e GLP), o ano
    inteiro nao cabe numa pagina: sem percorrer a paginacao, o script so
    enxerga ate julho.
    """
    if ano in _LISTAGEM_EM_CACHE:  # --tudo chama 12 vezes; baixa so na primeira
        return _LISTAGEM_EM_CACHE[ano]

    url_pasta = f"{PASTA_ANP}/{ano}"
    partes: list[str] = []
    vistos: set[str] = set()

    for pagina in range(max_paginas):
        url = url_pasta if pagina == 0 else f"{url_pasta}?b_start:int={pagina * 20}"
        resposta = sessao.get(url, timeout=120)
        resposta.raise_for_status()
        links = set(re.findall(r'href="([^"]+)"', resposta.text))
        if links <= vistos:  # a pagina nao trouxe nada novo: acabou
            break
        vistos |= links
        partes.append(resposta.text)

    print(f"  listagem de {ano}: {len(vistos)} links em {len(partes)} pagina(s)")
    _LISTAGEM_EM_CACHE[ano] = "\n".join(partes)
    return _LISTAGEM_EM_CACHE[ano]


def ler_csv_anp(conteudo: bytes) -> pd.DataFrame:
    """Le o CSV da ANP. Tenta latin-1 e utf-8, porque a codificacao varia."""
    for codificacao in ("latin-1", "utf-8"):
        try:
            return pd.read_csv(
                BytesIO(conteudo), sep=";", encoding=codificacao, dtype=str
            )
        except (UnicodeDecodeError, pd.errors.ParserError):
            continue
    raise RuntimeError("nao consegui ler o arquivo em latin-1 nem em utf-8")


# ---------------------------------------------------------------------------
# Tratamento e agregacao
# ---------------------------------------------------------------------------
def tratar(bruto: pd.DataFrame) -> pd.DataFrame:
    """Converte texto em numero e data, e fica so com o produto de interesse."""
    df = bruto.rename(
        columns={
            "Estado - Sigla": "uf",
            "Regiao - Sigla": "regiao",
            "Produto": "produto",
            "Data da Coleta": "data_texto",
            "Valor de Venda": "venda_texto",
        }
    )
    df = df[df["produto"].str.strip().str.upper() == PRODUTO].copy()

    # 6,29 vira 6.29; sem isso o preco fica texto e qualquer media falha
    df["preco"] = pd.to_numeric(
        df["venda_texto"].str.replace(",", ".", regex=False), errors="coerce"
    )
    # DD/MM/AAAA; sem format explicito o pandas adivinha e erra em dia <= 12
    df["data"] = pd.to_datetime(df["data_texto"], format="%d/%m/%Y", errors="coerce")

    antes = len(df)
    df = df.dropna(subset=["preco", "data", "uf"])
    descartadas = antes - len(df)
    if descartadas:
        print(f"  {descartadas} linhas descartadas (preco ou data invalidos)")
    return df


def resumir_por_semana(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega por semana e estado.

    A semana e a da segunda-feira da coleta, para o rotulo nao depender do
    dia em que a ANP publicou.
    """
    df = df.copy()
    df["inicio_semana"] = df["data"] - pd.to_timedelta(df["data"].dt.day_of_week, unit="D")

    resumo = (
        df.groupby(["inicio_semana", "uf"])
        .agg(
            preco_medio=("preco", "mean"),
            preco_min=("preco", "min"),
            preco_max=("preco", "max"),
            postos=("preco", "size"),
        )
        .reset_index()
    )
    resumo["preco_medio"] = resumo["preco_medio"].round(3)
    resumo["inicio_semana"] = resumo["inicio_semana"].dt.strftime("%Y-%m-%d")
    return resumo.sort_values(["inicio_semana", "uf"])


def atualizar_historico(novo: pd.DataFrame, caminho: Path = HISTORICO) -> pd.DataFrame:
    """Junta o resumo novo ao historico, substituindo as semanas recalculadas.

    Rodar duas vezes o mesmo mes nao duplica linha: as semanas presentes no
    arquivo novo sao removidas do historico antes da juncao.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if caminho.exists():
        antigo = pd.read_csv(caminho, dtype={"inicio_semana": str})
        antigo = antigo[~antigo["inicio_semana"].isin(set(novo["inicio_semana"]))]
        junto = pd.concat([antigo, novo], ignore_index=True)
    else:
        junto = novo

    junto = junto.sort_values(["inicio_semana", "uf"]).reset_index(drop=True)
    junto.to_csv(caminho, index=False)
    return junto


# ---------------------------------------------------------------------------
def coletar_mes(ano: int, mes: int, sessao: requests.Session) -> pd.DataFrame | None:
    print(f"procurando o arquivo de {mes:02d}/{ano} ...")
    url_pasta = f"{PASTA_ANP}/{ano}"
    html = baixar_listagem(ano, sessao)
    link = achar_link(html, mes, url_base=url_pasta + "/")
    if link is None:
        print(f"  nenhum arquivo de gasolina para {mes:02d}/{ano} na pasta do ano")
        return None

    print(f"  baixando {link.rsplit('/', 1)[-1]}")
    arquivo = sessao.get(link, timeout=300)
    arquivo.raise_for_status()

    bruto = ler_csv_anp(arquivo.content)
    df = tratar(bruto)
    print(f"  {len(df):,} coletas de {PRODUTO} em {df['uf'].nunique()} estados")
    return resumir_por_semana(df)


def meses_a_verificar(ano: int, mes: int, atras: int) -> list[tuple[int, int]]:
    """Do mais antigo ao mais novo, incluindo o mes de referencia.

    A ANP publica com atraso: em dezembro, o arquivo de novembro pode ainda
    nao existir. Olhar so o mes corrente deixaria novembro para tras para
    sempre, porque na semana seguinte o script ja estaria procurando outro mes.
    """
    lista = []
    for passo in range(atras, -1, -1):
        total = ano * 12 + (mes - 1) - passo
        lista.append((total // 12, total % 12 + 1))
    return lista


def main() -> int:
    hoje = date.today()
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--ano", type=int, default=hoje.year)
    analisador.add_argument("--mes", type=int, default=hoje.month)
    analisador.add_argument(
        "--tudo", action="store_true", help="varre todos os meses do ano"
    )
    analisador.add_argument(
        "--meses-atras", type=int, default=2,
        help="quantos meses anteriores tambem verificar (padrao 2)",
    )
    args = analisador.parse_args()

    if args.tudo:
        alvos = [(args.ano, mes) for mes in range(1, 13)]
    else:
        alvos = meses_a_verificar(args.ano, args.mes, args.meses_atras)

    sessao = requests.Session()
    sessao.headers.update(CABECALHO)

    resumos = []
    falhou_acesso = False
    for ano, mes in alvos:
        if (ano, mes) > (hoje.year, hoje.month):
            continue
        try:
            resumo = coletar_mes(ano, mes, sessao)
        except requests.HTTPError as erro:
            codigo = erro.response.status_code if erro.response is not None else "?"
            print(f"  falhou com HTTP {codigo}")
            falhou_acesso = True
            continue
        except requests.RequestException as erro:
            print(f"  falhou na rede: {type(erro).__name__}: {erro}")
            falhou_acesso = True
            continue
        if resumo is not None:
            resumos.append(resumo)

    if not resumos:
        print()
        if falhou_acesso:
            print("nao consegui acessar a fonte. historico mantido como estava.")
            return 1
        # a ANP ainda nao publicou: isso e normal, nao e falha do pipeline
        print("a ANP ainda nao publicou arquivo novo. historico mantido.")
        return 0

    historico = atualizar_historico(pd.concat(resumos, ignore_index=True))
    semanas = historico["inicio_semana"].nunique()
    print(f"\nhistorico: {len(historico):,} linhas, {semanas} semanas")
    print(f"ultima semana: {historico['inicio_semana'].max()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
