"""Simuladores. Funções puras: recebem números, devolvem números.

Nenhum simulador diz "compre" ou "não compre": eles mostram as consequências
de cada escolha para a pessoa decidir.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd


def _mensal(taxa_anual_pct: float) -> float:
    """Taxa anual em % → taxa mensal equivalente (fração)."""
    return (1 + taxa_anual_pct / 100) ** (1 / 12) - 1


# ---------------------------------------------------------------- Bola de neve
def numero_magico(preco: float, dividendo_por_cota: float) -> int:
    """Cotas necessárias para os dividendos do mês comprarem uma cota nova."""
    if preco <= 0 or dividendo_por_cota <= 0:
        raise ValueError("Preço e dividendo precisam ser maiores que zero.")
    return math.ceil(round(preco / dividendo_por_cota, 9))


@dataclass
class ResumoBolaDeNeve:
    meses: int
    cotas_inicio: int
    cotas_fim: int
    renda_fim: float
    patrimonio_fim: float
    total_aportado: float
    renda_fim_real: float
    patrimonio_fim_real: float
    recorde_compra: int
    mes_recorde: int

    @property
    def multiplicador(self) -> float:
        return self.patrimonio_fim / self.total_aportado if self.total_aportado else 0.0


def bola_de_neve(
    preco: float,
    dividendo_mensal: float,
    meses: int,
    cotas_iniciais: int,
    aporte_mensal: float = 0.0,
    valorizacao_aa: float = 0.0,
    crescimento_dividendo_aa: float = 0.0,
    inflacao_aa: float = 0.0,
) -> tuple[pd.DataFrame, ResumoBolaDeNeve]:
    """Reinveste todo dividendo (e o aporte) em cotas inteiras, mês a mês; o troco vira sobra.

    Cada linha mostra o mês no início: cotas que você tem, preço, rendimento do mês,
    cotas compradas com rendimento + aporte + sobra, sobra que fica e patrimônio
    (cotas × preço). Com valorização, crescimento e inflação em zero, reproduz a
    planilha clássica do "número mágico".
    """
    if preco <= 0 or dividendo_mensal < 0 or meses < 1 or cotas_iniciais < 0:
        raise ValueError("Valores inválidos para a simulação.")
    g_preco, g_div, inf = _mensal(valorizacao_aa), _mensal(crescimento_dividendo_aa), _mensal(inflacao_aa)
    cotas, sobra = cotas_iniciais, 0.0
    p, d = preco, dividendo_mensal
    aportado = cotas_iniciais * preco
    linhas = []
    recorde, mes_recorde = 0, 0
    for mes in range(1, meses + 1):
        rendimento = cotas * d
        caixa = rendimento + aporte_mensal + sobra
        compra = int(caixa // p) if p > 0 else 0
        sobra = caixa - compra * p
        deflator = (1 + inf) ** mes
        linhas.append(
            {
                "Ano": (mes - 1) // 12 + 1, "Mês": mes, "Cotas": cotas, "Preço da cota": p,
                "Dividendo por cota": d, "Rendimento": rendimento, "Aporte": aporte_mensal,
                "Cotas compradas": compra, "Sobra": sobra, "Patrimônio": cotas * p,
                "Rendimento (hoje)": rendimento / deflator, "Patrimônio (hoje)": cotas * p / deflator,
            }
        )
        if compra > recorde:
            recorde, mes_recorde = compra, mes
        aportado += aporte_mensal
        cotas += compra
        p *= 1 + g_preco
        d *= 1 + g_div
    df = pd.DataFrame(linhas)
    ultimo = df.iloc[-1]
    resumo = ResumoBolaDeNeve(
        meses=meses, cotas_inicio=cotas_iniciais, cotas_fim=int(ultimo["Cotas"]),
        renda_fim=float(ultimo["Rendimento"]), patrimonio_fim=float(ultimo["Patrimônio"]),
        total_aportado=aportado, renda_fim_real=float(ultimo["Rendimento (hoje)"]),
        patrimonio_fim_real=float(ultimo["Patrimônio (hoje)"]), recorde_compra=recorde, mes_recorde=mes_recorde,
    )
    return df, resumo


# ---------------------------------------------------------------- E se eu comprar?
@dataclass
class ResultadoCompra:
    quantidade: float
    custo_total: float
    preco_medio_antes: float | None
    preco_medio_depois: float
    quantidade_depois: float
    renda_anual_extra: float          # líquida, com base nos últimos 12 meses
    dy_compra: float | None           # % bruto sobre o preço pago
    peso_antes: float | None          # % do ativo na carteira
    peso_depois: float | None
    renda_mensal_antes: float
    renda_mensal_depois: float
    anos_para_se_pagar: float | None  # só com proventos, sem contar valorização
    cdi_mensal_equivalente: float     # o mesmo dinheiro no CDI, líquido de IR

    @property
    def renda_mensal_extra(self) -> float:
        return self.renda_anual_extra / 12


def e_se_comprar(
    quantidade: float,
    preco: float,
    taxas: float,
    proventos_cota_12m_bruto: float,
    proventos_cota_12m_liquido: float,
    quantidade_atual: float = 0.0,
    custo_atual: float = 0.0,
    valor_carteira: float = 0.0,
    valor_ativo_na_carteira: float = 0.0,
    renda_anual_carteira: float = 0.0,
    cdi_aa: float = 0.0,
    ir_cdi: float = 0.15,
) -> ResultadoCompra:
    if quantidade <= 0 or preco <= 0:
        raise ValueError("Quantidade e preço precisam ser maiores que zero.")
    custo = quantidade * preco + taxas
    nova_qtd = quantidade_atual + quantidade
    renda_extra = quantidade * proventos_cota_12m_liquido
    novo_total = valor_carteira + quantidade * preco
    return ResultadoCompra(
        quantidade=quantidade,
        custo_total=custo,
        preco_medio_antes=custo_atual / quantidade_atual if quantidade_atual > 0 else None,
        preco_medio_depois=(custo_atual + custo) / nova_qtd,
        quantidade_depois=nova_qtd,
        renda_anual_extra=renda_extra,
        dy_compra=proventos_cota_12m_bruto / preco * 100 if preco else None,
        peso_antes=valor_ativo_na_carteira / valor_carteira * 100 if valor_carteira > 0 else None,
        peso_depois=(valor_ativo_na_carteira + quantidade * preco) / novo_total * 100 if novo_total > 0 else None,
        renda_mensal_antes=renda_anual_carteira / 12,
        renda_mensal_depois=(renda_anual_carteira + renda_extra) / 12,
        anos_para_se_pagar=preco / proventos_cota_12m_liquido if proventos_cota_12m_liquido > 0 else None,
        cdi_mensal_equivalente=custo * _mensal(cdi_aa) * (1 - ir_cdi),
    )


# ---------------------------------------------------------------- Meta de renda
@dataclass
class ResultadoMeta:
    atingiu: bool
    meses: int | None
    patrimonio_final: float
    renda_final: float
    total_aportado: float
    serie: pd.DataFrame


def meta_de_renda(
    renda_alvo_mensal: float,
    patrimonio_inicial: float,
    aporte_mensal: float,
    rendimento_aa: float,
    valorizacao_aa: float = 0.0,
    reinvestir: bool = True,
    inflacao_aa: float = 0.0,
    corrigir_aporte: bool = True,
    max_anos: int = 60,
) -> ResultadoMeta:
    """Mês a mês: patrimônio valoriza, recebe aporte e (opcionalmente) os proventos.

    rendimento_aa = proventos líquidos por ano sobre o patrimônio (%).
    Com inflação, a renda-alvo e (opcionalmente) o aporte sobem junto com ela,
    para a meta continuar valendo o mesmo em dinheiro de hoje.
    """
    if renda_alvo_mensal <= 0 or rendimento_aa <= 0:
        raise ValueError("Renda desejada e rendimento precisam ser maiores que zero.")
    r_m, v_m, i_m = _mensal(rendimento_aa), _mensal(valorizacao_aa), _mensal(inflacao_aa)
    patrimonio, aportado = patrimonio_inicial, patrimonio_inicial
    linhas = []
    meses_meta = None
    for mes in range(1, max_anos * 12 + 1):
        fator_inf = (1 + i_m) ** mes
        alvo = renda_alvo_mensal * fator_inf
        aporte = aporte_mensal * (fator_inf if corrigir_aporte else 1)
        renda = patrimonio * r_m
        patrimonio = patrimonio * (1 + v_m) + aporte + (renda if reinvestir else 0)
        aportado += aporte
        linhas.append({"Mês": mes, "Ano": (mes - 1) // 12 + 1, "Patrimônio": patrimonio, "Renda mensal": renda,
                       "Meta corrigida": alvo, "Total aportado": aportado})
        if renda >= alvo:
            meses_meta = mes
            break
    serie = pd.DataFrame(linhas)
    ult = serie.iloc[-1]
    return ResultadoMeta(meses_meta is not None, meses_meta, float(ult["Patrimônio"]), float(ult["Renda mensal"]),
                         float(ult["Total aportado"]), serie)


def aporte_necessario(
    renda_alvo_mensal: float, patrimonio_inicial: float, anos: int, rendimento_aa: float,
    valorizacao_aa: float = 0.0, reinvestir: bool = True, inflacao_aa: float = 0.0,
) -> float:
    """Menor aporte mensal que atinge a meta no prazo (busca binária, precisão de R$ 1)."""
    def chega(aporte: float) -> bool:
        r = meta_de_renda(renda_alvo_mensal, patrimonio_inicial, aporte, rendimento_aa,
                          valorizacao_aa, reinvestir, inflacao_aa, max_anos=anos)
        return r.atingiu
    if chega(0):
        return 0.0
    baixo, alto = 0.0, 1000.0
    while not chega(alto):
        alto *= 2
        if alto > 1e9:
            raise ValueError("Meta inalcançável com esses parâmetros.")
    while alto - baixo > 1:
        meio = (baixo + alto) / 2
        baixo, alto = (baixo, meio) if chega(meio) else (meio, alto)
    return math.ceil(alto)


# ---------------------------------------------------------------- Comparar
def com_valor_investido(valor: float, preco: float | None, proventos_cota_12m_liquido: float) -> tuple[int, float]:
    """(cotas que dá para comprar, renda mensal líquida estimada) com um mesmo valor."""
    if not preco or preco <= 0:
        return 0, 0.0
    cotas = int(valor // preco)
    return cotas, cotas * proventos_cota_12m_liquido / 12


def base_100(serie: pd.Series) -> pd.Series:
    s = serie.dropna()
    return s / s.iloc[0] * 100 if not s.empty else s
