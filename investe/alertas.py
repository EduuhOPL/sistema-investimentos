"""Alertas de cada pessoa: preço-alvo, retorno em proventos e provento novo.

Ficam nas preferências da pessoa e são verificados quando ela abre o app
(o Streamlit Cloud gratuito não roda tarefas em segundo plano).
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone

from .modelos import Provento

PRECO_ABAIXO, PRECO_ACIMA, DY_ACIMA = "preco_abaixo", "preco_acima", "dy_acima"
TIPOS = {
    PRECO_ABAIXO: "ficar abaixo de (R$)",
    PRECO_ACIMA: "ficar acima de (R$)",
    DY_ACIMA: "render em proventos mais de (% ao ano)",
}
ATIVO, DISPARADO = "ativo", "disparado"
CHAVE = "alertas"
CHAVE_ULTIMO_PROVENTO = "ultimo_provento_visto"


@dataclass
class Alerta:
    ticker: str
    tipo: str
    valor: float
    id: str = ""
    status: str = ATIVO
    criado_em: str = ""
    disparado_em: str | None = None
    valor_disparo: float | None = None
    visto: bool = False

    def frase(self) -> str:
        v = f"{self.valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        if self.tipo == PRECO_ABAIXO:
            return f"{self.ticker} abaixo de R$ {v}"
        if self.tipo == PRECO_ACIMA:
            return f"{self.ticker} acima de R$ {v}"
        return f"{self.ticker} rendendo mais de {v}% ao ano em proventos"


def novo(ticker: str, tipo: str, valor: float) -> Alerta:
    if tipo not in TIPOS:
        raise ValueError("Tipo de alerta inválido.")
    if valor <= 0:
        raise ValueError("Informe um valor maior que zero.")
    return Alerta(ticker.upper().strip(), tipo, float(valor), uuid.uuid4().hex[:10],
                  criado_em=datetime.now(timezone.utc).isoformat())


def carregar(banco, usuario: str) -> list[Alerta]:
    return [Alerta(**a) for a in banco.pref_ler(usuario, CHAVE, []) or []]


def salvar(banco, usuario: str, alertas: list[Alerta]) -> None:
    banco.pref_gravar(usuario, CHAVE, [asdict(a) for a in alertas])


def verificar(alertas: list[Alerta], precos: dict[str, float | None], dys: dict[str, float | None]) -> list[Alerta]:
    """Marca como disparados os alertas cuja condição foi atingida. Devolve só os que dispararam agora."""
    agora = datetime.now(timezone.utc).isoformat()
    novos = []
    for a in alertas:
        if a.status != ATIVO:
            continue
        atual = dys.get(a.ticker) if a.tipo == DY_ACIMA else precos.get(a.ticker)
        if atual is None:
            continue
        bateu = (
            (a.tipo == PRECO_ABAIXO and atual <= a.valor)
            or (a.tipo == PRECO_ACIMA and atual >= a.valor)
            or (a.tipo == DY_ACIMA and atual >= a.valor)
        )
        if bateu:
            a.status, a.disparado_em, a.valor_disparo, a.visto = DISPARADO, agora, atual, False
            novos.append(a)
    return novos


def proventos_novos(banco, usuario: str, tickers: set[str], hoje: date, janela_dias: int = 45) -> list[Provento]:
    """Proventos que apareceram desde a última visita, dos ativos que a pessoa tem ou acompanha.

    Na primeira vez só guarda a referência, para não encher de avisos antigos.
    """
    lista = [p for p in banco.listar_proventos(usuario) if p.ticker in tickers and p.id is not None]
    if not lista:
        return []
    maior = max(p.id for p in lista)
    ultimo = banco.pref_ler(usuario, CHAVE_ULTIMO_PROVENTO)
    banco.pref_gravar(usuario, CHAVE_ULTIMO_PROVENTO, max(maior, ultimo or 0))
    if ultimo is None:
        return []
    limite = hoje - timedelta(days=janela_dias)
    return sorted(
        (p for p in lista if p.id > ultimo and (p.data_ex or p.data_com) >= limite),
        key=lambda p: p.data_com,
    )
