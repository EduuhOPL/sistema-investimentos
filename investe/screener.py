"""Filtro de ativos ("Encontrar ativos"). Função pura sobre uma tabela de dados.

É um filtro por números que a própria pessoa escolhe, não uma recomendação.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import pandas as pd

COLUNAS = ["ticker", "nome", "classe", "preco", "variacao", "volume", "dy", "pagamentos", "pl", "pvp", "roe", "setor"]


@dataclass
class Criterios:
    dy_min: float | None = None
    dy_max: float | None = None
    pagamentos_min: int | None = None
    pl_max: float | None = None
    lucro_positivo: bool = False
    pvp_max: float | None = None
    roe_min: float | None = None
    preco_max: float | None = None

    def descrever(self) -> list[str]:
        """Os critérios em frases curtas, para mostrar na tela."""
        f = []
        if self.dy_min is not None:
            f.append(f"retorno em proventos de pelo menos {self.dy_min:g}% ao ano")
        if self.dy_max is not None:
            f.append(f"retorno em proventos de até {self.dy_max:g}% (valores muito altos costumam ser pontuais)")
        if self.pagamentos_min:
            f.append(f"pelo menos {self.pagamentos_min} pagamentos nos últimos 12 meses")
        if self.lucro_positivo:
            f.append("empresa com lucro")
        if self.pl_max is not None:
            f.append(f"preço de até {self.pl_max:g} anos de lucro")
        if self.pvp_max is not None:
            f.append(f"preço até {self.pvp_max:g}× o patrimônio")
        if self.roe_min is not None:
            f.append(f"lucro de pelo menos {self.roe_min:g}% sobre o patrimônio")
        if self.preco_max is not None:
            f.append(f"preço por cota de até R$ {self.preco_max:g}")
        return [x.replace(".", ",") for x in f]


@dataclass(frozen=True)
class Busca:
    titulo: str
    descricao: str
    tipo: str  # "stock" (ações) ou "fund" (fundos imobiliários)
    criterios: Criterios
    icone: str


BUSCAS = {
    "renda_mensal": Busca(
        "Renda todo mês", "Fundos imobiliários que pagaram todo mês e com bom retorno em proventos.",
        "fund", Criterios(dy_min=8, dy_max=20, pagamentos_min=11), ":material/calendar_month:",
    ),
    "pagadoras": Busca(
        "Empresas que pagam bem", "Ações com bom retorno em proventos e que pagaram mais de uma vez no ano.",
        "stock", Criterios(dy_min=6, dy_max=25, pagamentos_min=2, lucro_positivo=True), ":material/payments:",
    ),
    "patrimonio": Busca(
        "Preço baixo perto do patrimônio", "Empresas com lucro, negociadas por até 1 vez o valor do patrimônio.",
        "stock", Criterios(pvp_max=1.0, lucro_positivo=True, roe_min=8), ":material/sell:",
    ),
    "cota_barata": Busca(
        "Cotas baratas para começar", "Fundos imobiliários com cota de até R$ 15 que pagam todo mês.",
        "fund", Criterios(preco_max=15, pagamentos_min=11), ":material/savings:",
    ),
}


def filtrar(df: pd.DataFrame, c: Criterios) -> pd.DataFrame:
    """Aplica os critérios. Ativo sem o dado pedido fica de fora (não dá para avaliar)."""
    if df.empty:
        return df
    m = pd.Series(True, index=df.index)

    def num(col):
        return pd.to_numeric(df[col], errors="coerce")

    if c.dy_min is not None:
        m &= num("dy") >= c.dy_min
    if c.dy_max is not None:
        m &= num("dy") <= c.dy_max
    if c.pagamentos_min:
        m &= num("pagamentos") >= c.pagamentos_min
    if c.lucro_positivo:
        m &= num("pl") > 0
    if c.pl_max is not None:
        m &= (num("pl") > 0) & (num("pl") <= c.pl_max)
    if c.pvp_max is not None:
        m &= (num("pvp") > 0) & (num("pvp") <= c.pvp_max)
    if c.roe_min is not None:
        m &= num("roe") >= c.roe_min
    if c.preco_max is not None:
        m &= num("preco") <= c.preco_max
    return df[m].sort_values(["dy", "volume"], ascending=[False, False], na_position="last").reset_index(drop=True)


def campos_usados(c: Criterios) -> set[str]:
    usados = {f.name for f in fields(c) if getattr(c, f.name) not in (None, False, 0)}
    mapa = {"dy_min": "dy", "dy_max": "dy", "pagamentos_min": "pagamentos", "pl_max": "pl", "lucro_positivo": "pl",
            "pvp_max": "pvp", "roe_min": "roe", "preco_max": "preco"}
    return {mapa[u] for u in usados}
