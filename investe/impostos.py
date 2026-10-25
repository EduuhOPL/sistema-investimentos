"""Regras de imposto sobre proventos (Fase 1).

Todas as alíquotas e limites vêm de config/impostos.toml.
A apuração de IR sobre vendas (DARF) fica para a Fase 2.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .modelos import ACAO, DIVIDENDO, JCP


def imposto_retido_na_fonte(tipo: str, valor_bruto: float, regras: dict, moeda: str = "BRL") -> float:
    """IR descontado automaticamente no pagamento, por provento."""
    if moeda != "BRL":  # proventos de fora: imposto retido no país de origem (ex.: 30% nos EUA)
        return valor_bruto * regras.get("exterior", {}).get("retencao_proventos", 0.0)
    if tipo == JCP:
        return valor_bruto * regras["jcp"]["aliquota_fonte"]
    return 0.0


def raiz_empresa(ticker: str) -> str:
    """PETR3 e PETR4 são a mesma empresa: o limite mensal vale por empresa."""
    return ticker.upper()[:4]


@dataclass
class AlertaDividendos:
    empresa: str
    mes: str  # AAAA-MM
    total: float
    limite: float
    excedeu: bool
    imposto_estimado: float

    @property
    def percentual_do_limite(self) -> float:
        return self.total / self.limite * 100 if self.limite else 0.0


def verificar_limite_dividendos(recebidos, classes: dict[str, str], regras: dict) -> list[AlertaDividendos]:
    """Soma dividendos de ações por empresa e mês e compara com o limite da Lei 15.270/2025.

    Devolve só os casos que passaram do limite ou chegaram perto (aviso_a_partir_de).
    """
    r = regras["dividendos"]
    limite = r["limite_mensal_por_empresa"]
    somas: dict[tuple[str, str], float] = defaultdict(float)
    for rec in recebidos:
        if rec.provento.tipo != DIVIDENDO or classes.get(rec.provento.ticker) != ACAO:
            continue
        mes = rec.data_referencia.strftime("%Y-%m")
        somas[(raiz_empresa(rec.provento.ticker), mes)] += rec.valor_bruto
    alertas = []
    for (empresa, mes), total in sorted(somas.items(), key=lambda x: (x[0][1], x[0][0]), reverse=True):
        if total < limite * r["aviso_a_partir_de"]:
            continue
        excedeu = total > limite
        if not excedeu:
            imposto = 0.0
        elif r["base"] == "excedente":
            imposto = (total - limite) * r["aliquota"]
        else:
            imposto = total * r["aliquota"]
        alertas.append(AlertaDividendos(empresa, mes, total, limite, excedeu, imposto))
    return alertas
