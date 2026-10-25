"""Cálculo de posições: quantidade, preço médio e lucro realizado.

Preço médio segue a regra da Receita Federal: custo de aquisição
(preço × quantidade + taxas) dividido pela quantidade. Vendas não mudam o
preço médio; reduzem o custo proporcionalmente.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .modelos import BONIFICACAO, COMPRA, DESDOBRAMENTO, GRUPAMENTO, VENDA, Operacao

EPS = 1e-9

# No mesmo dia: eventos societários primeiro, depois compras, depois vendas.
_ORDEM_NO_DIA = {DESDOBRAMENTO: 0, GRUPAMENTO: 0, BONIFICACAO: 0, COMPRA: 1, VENDA: 2}


class ErroOperacao(ValueError):
    """Operação impossível (ex.: vender mais do que se tem)."""


@dataclass
class Posicao:
    ticker: str
    quantidade: float = 0.0
    custo_total: float = 0.0
    lucro_realizado: float = 0.0
    total_aportado: float = 0.0
    primeira_compra: date | None = None
    # Os mesmos valores em reais, pelo câmbio de cada operação (iguais aos de cima para ativos da B3)
    custo_brl: float = 0.0
    lucro_realizado_brl: float = 0.0
    total_aportado_brl: float = 0.0

    @property
    def preco_medio(self) -> float:
        return self.custo_total / self.quantidade if self.quantidade > EPS else 0.0

    @property
    def aberta(self) -> bool:
        return self.quantidade > EPS


def ordenar(operacoes: list[Operacao]) -> list[Operacao]:
    return sorted(operacoes, key=lambda o: (o.data, _ORDEM_NO_DIA.get(o.tipo, 9), o.id or 0))


def validar_operacao(op: Operacao) -> None:
    if not op.ticker:
        raise ErroOperacao("Informe o código do ativo.")
    if op.tipo in (COMPRA, VENDA):
        if op.quantidade <= 0:
            raise ErroOperacao("A quantidade precisa ser maior que zero.")
        if op.preco <= 0:
            raise ErroOperacao("O preço precisa ser maior que zero.")
        if op.taxas < 0:
            raise ErroOperacao("Taxas não podem ser negativas.")
    elif op.tipo in (DESDOBRAMENTO, GRUPAMENTO):
        if not op.fator or op.fator <= 1:
            raise ErroOperacao("Informe o fator (maior que 1). Ex.: 1 ação vira 2 → fator 2.")
    elif op.tipo == BONIFICACAO:
        if op.quantidade <= 0:
            raise ErroOperacao("Informe a quantidade de ações recebidas.")
        if op.preco < 0:
            raise ErroOperacao("O custo atribuído não pode ser negativo.")
    else:
        raise ErroOperacao(f"Tipo de operação desconhecido: {op.tipo}")


def calcular_posicoes(operacoes: list[Operacao], ate: date | None = None) -> dict[str, Posicao]:
    """Posição de cada ativo ao fim do dia `ate` (ou hoje, se omitido)."""
    posicoes: dict[str, Posicao] = {}
    for op in ordenar(operacoes):
        if ate and op.data > ate:
            continue
        p = posicoes.setdefault(op.ticker, Posicao(op.ticker))
        fx = op.cambio or 1.0
        if op.tipo == COMPRA:
            custo = op.quantidade * op.preco + op.taxas
            p.quantidade += op.quantidade
            p.custo_total += custo
            p.total_aportado += custo
            p.custo_brl += custo * fx
            p.total_aportado_brl += custo * fx
            p.primeira_compra = p.primeira_compra or op.data
        elif op.tipo == VENDA:
            if op.quantidade > p.quantidade + EPS:
                raise ErroOperacao(
                    f"Venda de {op.quantidade:g} {op.ticker} em {op.data:%d/%m/%Y} "
                    f"maior que a posição na data ({p.quantidade:g})."
                )
            pm = p.preco_medio
            fracao = op.quantidade / p.quantidade
            custo_vendido = pm * op.quantidade
            custo_vendido_brl = p.custo_brl * fracao
            receita = op.quantidade * op.preco - op.taxas
            p.lucro_realizado += receita - custo_vendido
            p.lucro_realizado_brl += receita * fx - custo_vendido_brl
            p.custo_total -= custo_vendido
            p.custo_brl -= custo_vendido_brl
            p.quantidade -= op.quantidade
            if p.quantidade < EPS:
                p.quantidade, p.custo_total, p.custo_brl = 0.0, 0.0, 0.0
        elif op.tipo == DESDOBRAMENTO:
            p.quantidade *= op.fator
        elif op.tipo == GRUPAMENTO:
            p.quantidade /= op.fator
        elif op.tipo == BONIFICACAO:
            p.quantidade += op.quantidade
            p.custo_total += op.quantidade * op.preco
            p.custo_brl += op.quantidade * op.preco * fx
    return posicoes


def quantidade_em(operacoes: list[Operacao], ticker: str, data: date) -> float:
    """Quantidade do ativo ao fim do dia `data` (usada para saber quem tem direito ao provento)."""
    pos = calcular_posicoes([o for o in operacoes if o.ticker == ticker], ate=data)
    return pos[ticker].quantidade if ticker in pos else 0.0


def checar_nova_operacao(existentes: list[Operacao], nova: Operacao) -> None:
    """Valida a operação e confirma que o histórico continua possível com ela."""
    validar_operacao(nova)
    calcular_posicoes([o for o in existentes if o.ticker == nova.ticker] + [nova])


def checar_exclusao(existentes: list[Operacao], id_: int) -> None:
    """Impede excluir uma compra se isso deixar uma venda posterior impossível."""
    alvo = next((o for o in existentes if o.id == id_), None)
    if not alvo:
        return
    calcular_posicoes([o for o in existentes if o.ticker == alvo.ticker and o.id != id_])
