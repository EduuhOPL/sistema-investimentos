"""Agregador: escolhe a fonte, usa o cache e cai para a próxima fonte se uma falhar.

Regra geral de cada consulta:
1. Se há um dado salvo e ainda atual (dentro do TTL), usa ele.
2. Senão, tenta as fontes em ordem; a primeira que responder vence.
3. Se todas falharem, mostra o último dado salvo com um aviso.
4. Se não houver nada salvo, devolve vazio com o motivo.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

import pandas as pd

from ..config import FUSO, TTL
from ..db import Banco, agora_utc
from ..modelos import Ativo, Cotacao, Resultado
from ..registro import obter_log
from .base import ErroFonte, Provedor, SemCobertura
from .bcb import SERIES


def _cotacao_para_json(c: Cotacao) -> dict:
    d = asdict(c)
    d["horario"] = c.horario.isoformat()
    return d


def _cotacao_de_json(d: dict) -> Cotacao:
    d = dict(d)
    d["horario"] = datetime.fromisoformat(d["horario"])
    return Cotacao(**d)


def horario_local(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo(FUSO)).strftime("%d/%m/%Y %H:%M")


class Dados:
    def __init__(
        self,
        banco: Banco,
        fontes_cotacao: list[Provedor],
        fontes_historico: list[Provedor],
        fontes_proventos: list[Provedor],
        fontes_fundamentos: list[Provedor],
        fonte_macro,
        relogio: Callable[[], datetime] = agora_utc,
        ttl: dict | None = None,
        demonstracao: bool = False,
        fontes_lista: list[Provedor] | None = None,
        fonte_tesouro=None,
    ):
        self.banco = banco
        self.fontes_cotacao = fontes_cotacao
        self.fontes_historico = fontes_historico
        self.fontes_proventos = fontes_proventos
        self.fontes_fundamentos = fontes_fundamentos
        self.fonte_macro = fonte_macro
        self.relogio = relogio
        self.ttl = ttl or TTL
        self.demonstracao = demonstracao
        self.fontes_lista = fontes_lista or []
        self.fonte_tesouro = fonte_tesouro
        self.log = obter_log()

    # ---------- Fábricas ----------
    @classmethod
    def padrao(cls, banco: Banco, token_brapi: str | None = None) -> "Dados":
        from .bcb import BancoCentral
        from .brapi import Brapi
        from .tesouro import TesouroDireto
        from .yahoo import Yahoo

        yahoo = Yahoo()
        brapi = Brapi(token_brapi)
        return cls(
            banco,
            fontes_cotacao=[brapi, yahoo],
            fontes_historico=[yahoo],
            fontes_proventos=[yahoo],
            fontes_fundamentos=[yahoo],
            fonte_macro=BancoCentral(),
            fontes_lista=[brapi],
            fonte_tesouro=TesouroDireto(),
        )

    @classmethod
    def exemplo(cls, banco: Banco, hoje: date | None = None) -> "Dados":
        from .exemplo import Exemplo

        ex = Exemplo(hoje)
        return cls(banco, [ex], [ex], [ex], [ex], ex, demonstracao=True, fontes_lista=[ex], fonte_tesouro=ex)

    # ---------- Mecânica comum ----------
    def _tentar(self, fontes: list[Provedor], metodo: str, *args):
        erros = []
        for fonte in fontes:
            try:
                return getattr(fonte, metodo)(*args), fonte.nome
            except SemCobertura as e:
                self.log.debug("%s.%s%s pulado: %s", fonte.nome, metodo, args[:1], e)
            except ErroFonte as e:
                self.log.warning("%s.%s%s falhou: %s", fonte.nome, metodo, args[:1], e)
                erros.append(f"{fonte.nome}: {e}")
            except Exception as e:  # erro inesperado de biblioteca externa
                self.log.exception("%s.%s%s erro inesperado", fonte.nome, metodo, args[:1])
                erros.append(f"{fonte.nome}: erro inesperado ({type(e).__name__})")
        raise ErroFonte("; ".join(erros) or "nenhuma fonte disponível para este dado")

    def _fresco(self, quando: datetime, tipo: str) -> bool:
        return (self.relogio() - quando).total_seconds() < self.ttl[tipo]

    def _com_cache(self, chave, tipo, buscar, para_json, de_json, forcar=False) -> Resultado:
        salvo = self.banco.cache_ler(chave)
        if salvo and not forcar and self._fresco(salvo[2], tipo):
            return Resultado(de_json(salvo[0]), salvo[1], salvo[2])
        try:
            valor, fonte = buscar()
        except ErroFonte as e:
            if salvo:
                return Resultado(
                    de_json(salvo[0]), salvo[1], salvo[2],
                    aviso=f"Fontes indisponíveis agora; mostrando dado salvo em {horario_local(salvo[2])}.",
                    extras={"erro": str(e)},
                )
            return Resultado(None, aviso=f"Não foi possível obter o dado ({e}).")
        self.banco.cache_gravar(chave, para_json(valor), fonte, self.relogio())
        return Resultado(valor, fonte, self.relogio())

    # ---------- Cotações ----------
    def cotacao(self, ativo: Ativo, forcar: bool = False) -> Resultado[Cotacao]:
        return self._com_cache(
            f"cotacao:{ativo.bolsa}:{ativo.ticker}", "cotacao",
            lambda: self._tentar(self.fontes_cotacao, "cotacao", ativo.ticker, ativo.bolsa),
            _cotacao_para_json, _cotacao_de_json, forcar,
        )

    def cotacoes(self, ativos: list[Ativo], forcar: bool = False) -> dict[str, Resultado[Cotacao]]:
        if not ativos:
            return {}
        with ThreadPoolExecutor(max_workers=min(6, len(ativos))) as ex:
            resultados = list(ex.map(lambda a: self.cotacao(a, forcar), ativos))
        return {a.ticker: r for a, r in zip(ativos, resultados)}

    # ---------- Histórico ----------
    def historico(self, ticker: str, bolsa: str, inicio: date, forcar: bool = False) -> Resultado[pd.DataFrame]:
        chave = f"historico:{bolsa}:{ticker}"
        salvo = self.banco.cache_ler(chave)
        cobre = salvo and date.fromisoformat(salvo[0]["inicio"]) <= inicio
        if cobre and not forcar and self._fresco(salvo[2], "historico"):
            return Resultado(self.banco.ler_historico(ticker, inicio), salvo[1], salvo[2])
        inicio_busca = min(inicio, date.fromisoformat(salvo[0]["inicio"])) if salvo else inicio
        try:
            df, fonte = self._tentar(self.fontes_historico, "historico", ticker, bolsa, inicio_busca)
        except ErroFonte as e:
            guardado = self.banco.ler_historico(ticker, inicio)
            if not guardado.empty:
                return Resultado(
                    guardado, salvo[1] if salvo else None, salvo[2] if salvo else None,
                    aviso="Fontes indisponíveis agora; mostrando histórico salvo.", extras={"erro": str(e)},
                )
            return Resultado(None, aviso=f"Não foi possível obter o histórico de {ticker} ({e}).")
        self.banco.salvar_historico(ticker, df, fonte)
        self.banco.cache_gravar(chave, {"inicio": inicio_busca.isoformat()}, fonte, self.relogio())
        return Resultado(self.banco.ler_historico(ticker, inicio), fonte, self.relogio())

    # ---------- Proventos ----------
    def sincronizar_proventos(self, ativo: Ativo, inicio: date, forcar: bool = False) -> Resultado[int]:
        """Busca proventos na fonte e grava no banco. Valor = quantidade de eventos recebidos."""
        chave = f"proventos:{ativo.ticker}"
        salvo = self.banco.cache_ler(chave)
        cobre = salvo and date.fromisoformat(salvo[0]["inicio"]) <= inicio
        if cobre and not forcar and self._fresco(salvo[2], "proventos"):
            return Resultado(0, salvo[1], salvo[2])
        inicio_busca = min(inicio, date.fromisoformat(salvo[0]["inicio"])) if salvo else inicio
        try:
            lista, fonte = self._tentar(
                self.fontes_proventos, "proventos", ativo.ticker, ativo.bolsa, ativo.classe, inicio_busca
            )
        except ErroFonte as e:
            return Resultado(
                None, salvo[1] if salvo else None, salvo[2] if salvo else None,
                aviso=f"Não foi possível atualizar proventos de {ativo.ticker} ({e}).",
            )
        for p in lista:
            self.banco.salvar_provento(p)
        self.banco.cache_gravar(chave, {"inicio": inicio_busca.isoformat()}, fonte, self.relogio())
        return Resultado(len(lista), fonte, self.relogio())

    # ---------- Fundamentos e eventos ----------
    def fundamentos(self, ativo: Ativo, forcar: bool = False) -> Resultado[dict]:
        return self._com_cache(
            f"fundamentos:{ativo.ticker}", "fundamentos",
            lambda: self._tentar(self.fontes_fundamentos, "fundamentos", ativo.ticker, ativo.bolsa),
            lambda v: v, lambda v: v, forcar,
        )

    def eventos(self, ativo: Ativo) -> Resultado[list]:
        return self._com_cache(
            f"eventos:{ativo.ticker}", "eventos",
            lambda: self._tentar(self.fontes_historico, "eventos", ativo.ticker, ativo.bolsa),
            lambda v: v, lambda v: v,
        )

    # ---------- Macro (Banco Central) ----------
    def serie_macro(self, nome: str, inicio: date) -> Resultado[pd.Series]:
        codigo = SERIES[nome]

        def buscar():
            try:
                s = self.fonte_macro.serie(codigo, inicio)
            except ErroFonte:
                raise
            except Exception as e:
                self.log.exception("Banco Central erro inesperado")
                raise ErroFonte(f"erro inesperado ({type(e).__name__})") from e
            if s.empty:
                raise ErroFonte(f"série {nome} vazia")
            return s, self.fonte_macro.nome

        return self._com_cache(
            f"macro:{nome}:{inicio.isoformat()}", "macro", buscar,
            lambda s: {k.isoformat(): v for k, v in s.items()},
            lambda d: pd.Series({date.fromisoformat(k): v for k, v in d.items()}, dtype=float),
        )

    def indicador(self, nome: str, dias: int = 120) -> Resultado[tuple[date, float]]:
        """Último valor de uma série do Banco Central (ex.: SELIC_META, IPCA_12M)."""
        hoje = self.relogio().date()
        r = self.serie_macro(nome, hoje - timedelta(days=dias))
        if not r.ok or r.valor.empty:
            return Resultado(None, aviso=r.aviso)
        s = r.valor.sort_index()
        return Resultado((s.index[-1], float(s.iloc[-1])), r.fonte, r.atualizado_em, r.aviso)

    # ---------- Lista do mercado ----------
    def lista_mercado(self, tipo: str = "stock", limite: int = 100) -> Resultado[pd.DataFrame]:
        return self._com_cache(
            f"lista:{tipo}:{limite}", "cotacao",
            lambda: self._tentar(self.fontes_lista, "lista_mercado", tipo, limite),
            lambda df: df.to_dict(orient="records"),
            lambda registros: pd.DataFrame(registros),
        )

    # ---------- Economia ----------
    def acumulado_12m(self, nome: str) -> Resultado[tuple[date, float]]:
        """Índice mensal (ex.: IGPM) acumulado nos últimos 12 meses, em %."""
        hoje = self.relogio().date()
        r = self.serie_macro(nome, hoje - timedelta(days=430))
        if not r.ok or len(r.valor) < 12:
            return Resultado(None, aviso=r.aviso or "dados insuficientes")
        s = r.valor.sort_index().iloc[-12:]
        acumulado = (float((1 + s / 100).prod()) - 1) * 100
        return Resultado((s.index[-1], acumulado), r.fonte, r.atualizado_em, r.aviso)

    def tesouro(self) -> Resultado[pd.DataFrame]:
        def buscar():
            if self.fonte_tesouro is None:
                raise ErroFonte("sem fonte do Tesouro")
            try:
                return self.fonte_tesouro.titulos(), self.fonte_tesouro.nome
            except ErroFonte:
                raise
            except Exception as e:
                self.log.exception("Tesouro erro inesperado")
                raise ErroFonte(f"erro inesperado ({type(e).__name__})") from e

        def para_json(df):
            return [{k: (v.isoformat() if isinstance(v, date) else v) for k, v in linha.items()}
                    for linha in df.to_dict(orient="records")]

        def de_json(registros):
            df = pd.DataFrame(registros)
            for col in ("vencimento", "data_base"):
                if col in df:
                    df[col] = pd.to_datetime(df[col]).dt.date
            return df

        return self._com_cache("tesouro:titulos", "macro", buscar, para_json, de_json)

    # ---------- Câmbio ----------
    SERIE_PTAX = {"USD": "DOLAR_PTAX", "EUR": "EURO_PTAX"}

    def cambio(self, moeda: str) -> Resultado[float]:
        """Quantos reais vale 1 unidade da moeda agora (ex.: USD → 5,40)."""
        moeda = (moeda or "BRL").strip()
        if moeda == "BRL":
            return Resultado(1.0, "—", self.relogio())
        if moeda == "GBp":  # bolsa de Londres cota em centavos de libra
            r = self.cambio("GBP")
            return Resultado(r.valor / 100 if r.ok else None, r.fonte, r.atualizado_em, r.aviso)
        cot = self.cotacao(Ativo(f"{moeda.upper()}BRL=X", "ACAO", bolsa="INDICE"))
        if cot.ok and cot.valor.preco > 0:
            return Resultado(cot.valor.preco, cot.fonte, cot.atualizado_em, cot.aviso)
        serie = self.SERIE_PTAX.get(moeda.upper())
        if serie:
            r = self.indicador(serie, 15)
            if r.ok:
                return Resultado(r.valor[1], r.fonte, r.atualizado_em, r.aviso)
        return Resultado(None, aviso=f"Câmbio de {moeda} indisponível agora.")

    def cambio_em(self, moeda: str, dia: date) -> Resultado[float]:
        """Câmbio de um dia passado (para o custo em reais de uma compra). Usa o último dia útil até a data."""
        moeda = (moeda or "BRL").strip().upper()
        if moeda == "BRL":
            return Resultado(1.0, "—", self.relogio())
        serie = self.SERIE_PTAX.get(moeda)
        if serie:
            r = self.serie_macro(serie, dia - timedelta(days=10))
            if r.ok and not r.valor.empty:
                s = r.valor.sort_index()
                s = s[[d <= dia for d in s.index]]
                if not s.empty:
                    return Resultado(float(s.iloc[-1]), r.fonte, r.atualizado_em)
        h = self.historico(f"{moeda}BRL=X", "INDICE", dia - timedelta(days=10))
        if h.ok and not h.valor.empty:
            df = h.valor[h.valor["data"] <= dia]
            if not df.empty:
                return Resultado(float(df["fechamento"].iloc[-1]), h.fonte, h.atualizado_em)
        return self.cambio(moeda)
