"""Banco de dados: SQLite no seu computador ou Postgres na nuvem (Supabase).

O mesmo código funciona nos dois. Qual usar é decidido pela URL do banco:
um caminho de arquivo → SQLite local; uma URL "postgresql://..." → nuvem.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite

from .modelos import FONTE_MANUAL, TIPOS_OPERACAO, TIPOS_PROVENTO, Ativo, Operacao, Provento

meta = sa.MetaData()


def _lista_sql(valores: list[str]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


ativos = sa.Table(
    "ativos", meta,
    sa.Column("ticker", sa.Text, primary_key=True),
    sa.Column("nome", sa.Text),
    sa.Column("classe", sa.Text, nullable=False),
    sa.Column("bolsa", sa.Text, nullable=False, server_default="B3"),
    sa.Column("moeda", sa.Text, nullable=False, server_default="BRL"),
    sa.Column("fuso", sa.Text, nullable=False, server_default="America/Sao_Paulo"),
)

operacoes = sa.Table(
    "operacoes", meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("data", sa.Text, nullable=False),
    sa.Column("ticker", sa.Text, sa.ForeignKey("ativos.ticker"), nullable=False),
    sa.Column("tipo", sa.Text, nullable=False),
    sa.Column("quantidade", sa.Float, nullable=False, server_default="0"),
    sa.Column("preco", sa.Float, nullable=False, server_default="0"),
    sa.Column("taxas", sa.Float, nullable=False, server_default="0"),
    sa.Column("fator", sa.Float),
    sa.Column("observacao", sa.Text),
    sa.Column("criado_em", sa.Text, nullable=False),
    sa.CheckConstraint(f"tipo IN ({_lista_sql(TIPOS_OPERACAO)})", name="ck_operacoes_tipo"),
    sa.Index("idx_operacoes_ticker", "ticker", "data"),
)

proventos = sa.Table(
    "proventos", meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("ticker", sa.Text, nullable=False),
    sa.Column("tipo", sa.Text, nullable=False),
    sa.Column("data_com", sa.Text, nullable=False),
    sa.Column("data_ex", sa.Text),
    sa.Column("data_pagamento", sa.Text),
    sa.Column("valor_por_cota", sa.Float, nullable=False),
    sa.Column("moeda", sa.Text, nullable=False, server_default="BRL"),
    sa.Column("fonte", sa.Text, nullable=False),
    sa.Column("atualizado_em", sa.Text, nullable=False),
    # 1 = você excluiu; a fonte automática não o recria
    sa.Column("ignorado", sa.Integer, nullable=False, server_default="0"),
    sa.CheckConstraint(f"tipo IN ({_lista_sql(TIPOS_PROVENTO)})", name="ck_proventos_tipo"),
    sa.Index("idx_proventos_ticker", "ticker", "data_com"),
)

historico_precos = sa.Table(
    "historico_precos", meta,
    sa.Column("ticker", sa.Text, primary_key=True),
    sa.Column("data", sa.Text, primary_key=True),
    sa.Column("abertura", sa.Float),
    sa.Column("maxima", sa.Float),
    sa.Column("minima", sa.Float),
    sa.Column("fechamento", sa.Float),
    sa.Column("fechamento_ajustado", sa.Float),
    sa.Column("volume", sa.Float),
    sa.Column("fonte", sa.Text),
)

cache = sa.Table(
    "cache", meta,
    sa.Column("chave", sa.Text, primary_key=True),
    sa.Column("valor", sa.Text, nullable=False),
    sa.Column("fonte", sa.Text),
    sa.Column("atualizado_em", sa.Text, nullable=False),
)

configuracoes = sa.Table(
    "configuracoes", meta,
    sa.Column("chave", sa.Text, primary_key=True),
    sa.Column("valor", sa.Text),
)


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _data(texto: str | None) -> date | None:
    return date.fromisoformat(texto) if texto else None


def normalizar_url(destino: str | Path) -> str:
    """Caminho de arquivo → SQLite; postgres:// ou postgresql:// → driver psycopg."""
    texto = str(destino).strip()
    for prefixo in ("postgresql+psycopg://", "postgresql://", "postgres://"):
        if texto.startswith(prefixo):
            return "postgresql+psycopg://" + texto[len(prefixo):]
    if texto.startswith("sqlite://"):
        return texto
    return f"sqlite:///{Path(texto).resolve()}"


class Banco:
    """Acesso ao banco. Seguro para várias threads (pool de conexões)."""

    def __init__(self, destino: str | Path):
        url = normalizar_url(destino)
        self.nuvem = url.startswith("postgresql")
        if self.nuvem:
            self.engine = sa.create_engine(
                url,
                pool_pre_ping=True,  # a nuvem fecha conexões paradas
                pool_size=5,
                max_overflow=5,
                pool_recycle=300,
                connect_args={"prepare_threshold": None, "connect_timeout": 15},
            )
        else:
            caminho = Path(url.removeprefix("sqlite:///"))
            caminho.parent.mkdir(parents=True, exist_ok=True)
            self.engine = sa.create_engine(url, connect_args={"timeout": 30, "check_same_thread": False})

            @sa.event.listens_for(self.engine, "connect")
            def _pragmas(con, _):
                con.execute("PRAGMA foreign_keys = ON")
                con.execute("PRAGMA journal_mode = WAL")

        meta.create_all(self.engine)
        self._migrar()

    @property
    def descricao(self) -> str:
        if self.nuvem:
            return f"nuvem ({self.engine.url.host})"
        return f"arquivo local ({self.engine.url.database})"

    def _migrar(self) -> None:
        """Atualiza bancos criados por versões anteriores."""
        colunas = {c["name"] for c in sa.inspect(self.engine).get_columns("proventos")}
        if "ignorado" not in colunas:
            with self.engine.begin() as con:
                con.execute(sa.text("ALTER TABLE proventos ADD COLUMN ignorado INTEGER NOT NULL DEFAULT 0"))

    def _insert(self, tabela):
        return (postgresql.insert if self.nuvem else sqlite.insert)(tabela)

    # ---------- Ativos ----------
    def salvar_ativo(self, ativo: Ativo) -> None:
        ins = self._insert(ativos).values(
            ticker=ativo.ticker, nome=ativo.nome, classe=ativo.classe,
            bolsa=ativo.bolsa, moeda=ativo.moeda, fuso=ativo.fuso,
        )
        stmt = ins.on_conflict_do_update(
            index_elements=["ticker"],
            set_={
                "nome": sa.func.coalesce(ins.excluded.nome, ativos.c.nome),
                "classe": ins.excluded.classe, "bolsa": ins.excluded.bolsa,
                "moeda": ins.excluded.moeda, "fuso": ins.excluded.fuso,
            },
        )
        with self.engine.begin() as con:
            con.execute(stmt)

    def obter_ativo(self, ticker: str) -> Ativo | None:
        with self.engine.connect() as con:
            linha = con.execute(sa.select(ativos).where(ativos.c.ticker == ticker)).mappings().first()
        return Ativo(**linha) if linha else None

    def listar_ativos(self) -> list[Ativo]:
        with self.engine.connect() as con:
            linhas = con.execute(sa.select(ativos).order_by(ativos.c.ticker)).mappings().all()
        return [Ativo(**l) for l in linhas]

    # ---------- Operações ----------
    def adicionar_operacao(self, op: Operacao) -> int:
        stmt = (
            sa.insert(operacoes)
            .values(
                data=op.data.isoformat(), ticker=op.ticker, tipo=op.tipo, quantidade=op.quantidade,
                preco=op.preco, taxas=op.taxas, fator=op.fator, observacao=op.observacao,
                criado_em=agora_utc().isoformat(),
            )
            .returning(operacoes.c.id)
        )
        with self.engine.begin() as con:
            return int(con.execute(stmt).scalar_one())

    def listar_operacoes(self, ticker: str | None = None) -> list[Operacao]:
        q = sa.select(operacoes).order_by(operacoes.c.data, operacoes.c.id)
        if ticker:
            q = q.where(operacoes.c.ticker == ticker)
        with self.engine.connect() as con:
            linhas = con.execute(q).mappings().all()
        return [
            Operacao(
                data=date.fromisoformat(l["data"]), ticker=l["ticker"], tipo=l["tipo"],
                quantidade=l["quantidade"], preco=l["preco"], taxas=l["taxas"],
                fator=l["fator"], observacao=l["observacao"], id=l["id"],
            )
            for l in linhas
        ]

    def excluir_operacao(self, id_: int) -> None:
        with self.engine.begin() as con:
            con.execute(sa.delete(operacoes).where(operacoes.c.id == id_))

    # ---------- Proventos ----------
    def salvar_provento(self, p: Provento) -> int:
        """Grava um provento.

        Para fontes automáticas, um evento já salvo (mesmo ativo, data-com e fonte)
        é atualizado só no valor, preservando o tipo que você tenha corrigido.
        """
        agora = agora_utc().isoformat()
        data_ex = p.data_ex.isoformat() if p.data_ex else None
        data_pag = p.data_pagamento.isoformat() if p.data_pagamento else None
        with self.engine.begin() as con:
            if p.fonte != FONTE_MANUAL:
                existente = con.execute(
                    sa.select(proventos.c.id).where(
                        proventos.c.ticker == p.ticker,
                        proventos.c.data_com == p.data_com.isoformat(),
                        proventos.c.fonte == p.fonte,
                    )
                ).scalar()
                if existente is not None:
                    con.execute(
                        sa.update(proventos)
                        .where(proventos.c.id == existente)
                        .values(
                            valor_por_cota=p.valor_por_cota,
                            data_ex=sa.func.coalesce(data_ex, proventos.c.data_ex),
                            data_pagamento=sa.func.coalesce(data_pag, proventos.c.data_pagamento),
                            atualizado_em=agora,
                        )
                    )
                    return int(existente)
            novo = con.execute(
                sa.insert(proventos)
                .values(
                    ticker=p.ticker, tipo=p.tipo, data_com=p.data_com.isoformat(), data_ex=data_ex,
                    data_pagamento=data_pag, valor_por_cota=p.valor_por_cota, moeda=p.moeda,
                    fonte=p.fonte, atualizado_em=agora, ignorado=0,
                )
                .returning(proventos.c.id)
            ).scalar_one()
            return int(novo)

    def listar_proventos(self, ticker: str | None = None) -> list[Provento]:
        q = sa.select(proventos).where(proventos.c.ignorado == 0).order_by(proventos.c.data_com, proventos.c.id)
        if ticker:
            q = q.where(proventos.c.ticker == ticker)
        with self.engine.connect() as con:
            linhas = con.execute(q).mappings().all()
        return [
            Provento(
                ticker=l["ticker"], tipo=l["tipo"], data_com=date.fromisoformat(l["data_com"]),
                valor_por_cota=l["valor_por_cota"], fonte=l["fonte"],
                data_ex=_data(l["data_ex"]), data_pagamento=_data(l["data_pagamento"]),
                moeda=l["moeda"], id=l["id"],
            )
            for l in linhas
        ]

    def atualizar_provento(self, id_: int, tipo: str, data_pagamento: date | None) -> None:
        with self.engine.begin() as con:
            con.execute(
                sa.update(proventos)
                .where(proventos.c.id == id_)
                .values(
                    tipo=tipo,
                    data_pagamento=data_pagamento.isoformat() if data_pagamento else None,
                    atualizado_em=agora_utc().isoformat(),
                )
            )

    def excluir_provento(self, id_: int) -> None:
        """Manual: apaga. Automático: marca como ignorado, para a fonte não recriá-lo."""
        with self.engine.begin() as con:
            con.execute(sa.delete(proventos).where(proventos.c.id == id_, proventos.c.fonte == FONTE_MANUAL))
            con.execute(sa.update(proventos).where(proventos.c.id == id_).values(ignorado=1))

    # ---------- Histórico de preços ----------
    def salvar_historico(self, ticker: str, df: pd.DataFrame, fonte: str) -> None:
        if df is None or df.empty:
            return
        linhas = [
            {
                "ticker": ticker, "data": pd.Timestamp(r.data).date().isoformat(),
                "abertura": _num(r.abertura), "maxima": _num(r.maxima), "minima": _num(r.minima),
                "fechamento": _num(r.fechamento), "fechamento_ajustado": _num(r.fechamento_ajustado),
                "volume": _num(r.volume), "fonte": fonte,
            }
            for r in df.itertuples(index=False)
        ]
        ins = self._insert(historico_precos)
        stmt = ins.on_conflict_do_update(
            index_elements=["ticker", "data"],
            set_={c: ins.excluded[c] for c in
                  ("abertura", "maxima", "minima", "fechamento", "fechamento_ajustado", "volume", "fonte")},
        )
        with self.engine.begin() as con:
            for i in range(0, len(linhas), 500):
                con.execute(stmt, linhas[i:i + 500])

    def ler_historico(self, ticker: str, inicio: date | None = None) -> pd.DataFrame:
        q = sa.select(historico_precos).where(historico_precos.c.ticker == ticker).order_by(historico_precos.c.data)
        if inicio:
            q = q.where(historico_precos.c.data >= inicio.isoformat())
        with self.engine.connect() as con:
            linhas = con.execute(q).mappings().all()
        df = pd.DataFrame([dict(l) for l in linhas], columns=[c.name for c in historico_precos.columns])
        if not df.empty:
            df["data"] = pd.to_datetime(df["data"]).dt.date
        return df

    # ---------- Cache ----------
    def cache_ler(self, chave: str) -> tuple[object, str | None, datetime] | None:
        with self.engine.connect() as con:
            linha = con.execute(sa.select(cache).where(cache.c.chave == chave)).mappings().first()
        if not linha:
            return None
        return json.loads(linha["valor"]), linha["fonte"], datetime.fromisoformat(linha["atualizado_em"])

    def cache_gravar(self, chave: str, valor: object, fonte: str | None, quando: datetime | None = None) -> None:
        ins = self._insert(cache).values(
            chave=chave, valor=json.dumps(valor, default=str), fonte=fonte,
            atualizado_em=(quando or agora_utc()).isoformat(),
        )
        stmt = ins.on_conflict_do_update(
            index_elements=["chave"],
            set_={"valor": ins.excluded.valor, "fonte": ins.excluded.fonte, "atualizado_em": ins.excluded.atualizado_em},
        )
        with self.engine.begin() as con:
            con.execute(stmt)

    def cache_limpar(self) -> None:
        with self.engine.begin() as con:
            con.execute(sa.delete(cache))

    # ---------- Configurações ----------
    def config_ler(self, chave: str, padrao: str | None = None) -> str | None:
        with self.engine.connect() as con:
            valor = con.execute(sa.select(configuracoes.c.valor).where(configuracoes.c.chave == chave)).first()
        return valor[0] if valor else padrao

    def config_gravar(self, chave: str, valor: str | None) -> None:
        ins = self._insert(configuracoes).values(chave=chave, valor=valor)
        stmt = ins.on_conflict_do_update(index_elements=["chave"], set_={"valor": ins.excluded.valor})
        with self.engine.begin() as con:
            con.execute(stmt)


def _num(v) -> float | None:
    try:
        if v is None or pd.isna(v):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None
