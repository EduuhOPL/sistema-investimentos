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

# Dono dos dados no modo de uso individual (sem login por e-mail)
USUARIO_LOCAL = "local"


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
    sa.Column("usuario_id", sa.Text, nullable=False, server_default=USUARIO_LOCAL),
    sa.Column("data", sa.Text, nullable=False),
    sa.Column("ticker", sa.Text, sa.ForeignKey("ativos.ticker"), nullable=False),
    sa.Column("tipo", sa.Text, nullable=False),
    sa.Column("quantidade", sa.Float, nullable=False, server_default="0"),
    sa.Column("preco", sa.Float, nullable=False, server_default="0"),
    sa.Column("taxas", sa.Float, nullable=False, server_default="0"),
    sa.Column("fator", sa.Float),
    sa.Column("observacao", sa.Text),
    sa.Column("cambio", sa.Float),
    sa.Column("criado_em", sa.Text, nullable=False),
    sa.CheckConstraint(f"tipo IN ({_lista_sql(TIPOS_OPERACAO)})", name="ck_operacoes_tipo"),
    sa.Index("idx_operacoes_usuario", "usuario_id", "ticker", "data"),
)

proventos = sa.Table(
    "proventos", meta,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    # NULL = provento automático (dado de mercado, vale para todos); preenchido = cadastro manual dessa pessoa
    sa.Column("usuario_id", sa.Text),
    sa.Column("ticker", sa.Text, nullable=False),
    sa.Column("tipo", sa.Text, nullable=False),
    sa.Column("data_com", sa.Text, nullable=False),
    sa.Column("data_ex", sa.Text),
    sa.Column("data_pagamento", sa.Text),
    sa.Column("valor_por_cota", sa.Float, nullable=False),
    sa.Column("moeda", sa.Text, nullable=False, server_default="BRL"),
    sa.Column("fonte", sa.Text, nullable=False),
    sa.Column("atualizado_em", sa.Text, nullable=False),
    # legado (versões de usuário único); hoje as exclusões ficam em proventos_ajustes
    sa.Column("ignorado", sa.Integer, nullable=False, server_default="0"),
    sa.CheckConstraint(f"tipo IN ({_lista_sql(TIPOS_PROVENTO)})", name="ck_proventos_tipo"),
    sa.Index("idx_proventos_ticker", "ticker", "data_com"),
)

# Correções que cada pessoa faz em proventos automáticos (tipo, data de pagamento, exclusão)
proventos_ajustes = sa.Table(
    "proventos_ajustes", meta,
    sa.Column("usuario_id", sa.Text, primary_key=True),
    sa.Column("provento_id", sa.Integer, sa.ForeignKey("proventos.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("tipo", sa.Text),
    sa.Column("data_pagamento", sa.Text),
    sa.Column("ignorado", sa.Integer, nullable=False, server_default="0"),
)

# Preferências de cada pessoa (ex.: lista de ativos que acompanha)
preferencias = sa.Table(
    "preferencias", meta,
    sa.Column("usuario_id", sa.Text, primary_key=True),
    sa.Column("chave", sa.Text, primary_key=True),
    sa.Column("valor", sa.Text),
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
        insp = sa.inspect(self.engine)
        col_prov = {c["name"] for c in insp.get_columns("proventos")}
        col_ops = {c["name"] for c in insp.get_columns("operacoes")}
        with self.engine.begin() as con:
            if "ignorado" not in col_prov:
                con.execute(sa.text("ALTER TABLE proventos ADD COLUMN ignorado INTEGER NOT NULL DEFAULT 0"))
            if "cambio" not in col_ops:
                con.execute(sa.text("ALTER TABLE operacoes ADD COLUMN cambio FLOAT"))
            if "usuario_id" not in col_ops:
                con.execute(sa.text(f"ALTER TABLE operacoes ADD COLUMN usuario_id TEXT NOT NULL DEFAULT '{USUARIO_LOCAL}'"))
            if "usuario_id" not in col_prov:
                con.execute(sa.text("ALTER TABLE proventos ADD COLUMN usuario_id TEXT"))
                con.execute(
                    sa.text(f"UPDATE proventos SET usuario_id = '{USUARIO_LOCAL}' WHERE fonte = :manual"),
                    {"manual": FONTE_MANUAL},
                )
            con.execute(sa.text("CREATE INDEX IF NOT EXISTS idx_operacoes_usuario ON operacoes (usuario_id, ticker, data)"))
            con.execute(sa.text("CREATE INDEX IF NOT EXISTS idx_proventos_usuario ON proventos (usuario_id)"))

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

    # ---------- Operações (cada pessoa vê só as suas) ----------
    def adicionar_operacao(self, usuario: str, op: Operacao) -> int:
        stmt = (
            sa.insert(operacoes)
            .values(
                usuario_id=usuario, data=op.data.isoformat(), ticker=op.ticker, tipo=op.tipo,
                quantidade=op.quantidade, preco=op.preco, taxas=op.taxas, fator=op.fator,
                observacao=op.observacao, cambio=op.cambio, criado_em=agora_utc().isoformat(),
            )
            .returning(operacoes.c.id)
        )
        with self.engine.begin() as con:
            return int(con.execute(stmt).scalar_one())

    def listar_operacoes(self, usuario: str, ticker: str | None = None) -> list[Operacao]:
        q = sa.select(operacoes).where(operacoes.c.usuario_id == usuario).order_by(operacoes.c.data, operacoes.c.id)
        if ticker:
            q = q.where(operacoes.c.ticker == ticker)
        with self.engine.connect() as con:
            linhas = con.execute(q).mappings().all()
        return [
            Operacao(
                data=date.fromisoformat(l["data"]), ticker=l["ticker"], tipo=l["tipo"],
                quantidade=l["quantidade"], preco=l["preco"], taxas=l["taxas"],
                fator=l["fator"], observacao=l["observacao"], id=l["id"], cambio=l["cambio"],
            )
            for l in linhas
        ]

    def adicionar_operacoes(self, usuario: str, ops: list[Operacao]) -> int:
        """Várias de uma vez (importação), tudo ou nada."""
        agora = agora_utc().isoformat()
        linhas = [
            dict(usuario_id=usuario, data=o.data.isoformat(), ticker=o.ticker, tipo=o.tipo, quantidade=o.quantidade,
                 preco=o.preco, taxas=o.taxas, fator=o.fator, observacao=o.observacao, cambio=o.cambio, criado_em=agora)
            for o in ops
        ]
        if linhas:
            with self.engine.begin() as con:
                con.execute(sa.insert(operacoes), linhas)
        return len(linhas)

    def excluir_operacao(self, usuario: str, id_: int) -> None:
        with self.engine.begin() as con:
            con.execute(sa.delete(operacoes).where(operacoes.c.id == id_, operacoes.c.usuario_id == usuario))

    # ---------- Proventos ----------
    def salvar_provento(self, p: Provento, usuario: str | None = None) -> int:
        """Grava um provento.

        Manual: pertence a quem cadastrou (usuario obrigatório).
        Automático: dado de mercado, compartilhado; um evento já salvo (mesmo ativo,
        data-com e fonte) é atualizado só no valor e nas datas.
        """
        manual = p.fonte == FONTE_MANUAL
        if manual and not usuario:
            raise ValueError("provento manual precisa de usuário")
        agora = agora_utc().isoformat()
        data_ex = p.data_ex.isoformat() if p.data_ex else None
        data_pag = p.data_pagamento.isoformat() if p.data_pagamento else None
        with self.engine.begin() as con:
            if not manual:
                existente = con.execute(
                    sa.select(proventos.c.id).where(
                        proventos.c.ticker == p.ticker,
                        proventos.c.data_com == p.data_com.isoformat(),
                        proventos.c.fonte == p.fonte,
                        proventos.c.usuario_id.is_(None),
                    )
                ).scalar()
                if existente is not None:
                    valores = {"valor_por_cota": p.valor_por_cota, "atualizado_em": agora}
                    if data_ex:
                        valores["data_ex"] = data_ex
                    if data_pag:
                        valores["data_pagamento"] = data_pag
                    con.execute(sa.update(proventos).where(proventos.c.id == existente).values(**valores))
                    return int(existente)
            novo = con.execute(
                sa.insert(proventos)
                .values(
                    usuario_id=usuario if manual else None, ticker=p.ticker, tipo=p.tipo,
                    data_com=p.data_com.isoformat(), data_ex=data_ex, data_pagamento=data_pag,
                    valor_por_cota=p.valor_por_cota, moeda=p.moeda, fonte=p.fonte,
                    atualizado_em=agora, ignorado=0,
                )
                .returning(proventos.c.id)
            ).scalar_one()
            return int(novo)

    def listar_proventos(self, usuario: str | None = None, ticker: str | None = None) -> list[Provento]:
        """Proventos automáticos + os manuais da pessoa, já com as correções dela.
        Sem usuário: só os automáticos (dados de mercado)."""
        aj = proventos_ajustes
        q = (
            sa.select(
                proventos,
                sa.func.coalesce(aj.c.tipo, proventos.c.tipo).label("tipo_final"),
                sa.func.coalesce(aj.c.data_pagamento, proventos.c.data_pagamento).label("pagamento_final"),
            )
            .select_from(
                proventos.outerjoin(aj, sa.and_(aj.c.provento_id == proventos.c.id, aj.c.usuario_id == usuario))
            )
            .where(proventos.c.ignorado == 0, sa.or_(aj.c.ignorado.is_(None), aj.c.ignorado == 0))
            .order_by(proventos.c.data_com, proventos.c.id)
        )
        if usuario:
            q = q.where(sa.or_(proventos.c.usuario_id.is_(None), proventos.c.usuario_id == usuario))
        else:
            q = q.where(proventos.c.usuario_id.is_(None))
        if ticker:
            q = q.where(proventos.c.ticker == ticker)
        with self.engine.connect() as con:
            linhas = con.execute(q).mappings().all()
        return [
            Provento(
                ticker=l["ticker"], tipo=l["tipo_final"], data_com=date.fromisoformat(l["data_com"]),
                valor_por_cota=l["valor_por_cota"], fonte=l["fonte"],
                data_ex=_data(l["data_ex"]), data_pagamento=_data(l["pagamento_final"]),
                moeda=l["moeda"], id=l["id"],
            )
            for l in linhas
        ]

    def _dono_provento(self, con, id_: int) -> tuple[bool, str | None]:
        linha = con.execute(sa.select(proventos.c.usuario_id).where(proventos.c.id == id_)).first()
        return (linha is not None, linha[0] if linha else None)

    def _ajustar(self, con, usuario: str, id_: int, **valores) -> None:
        ins = self._insert(proventos_ajustes).values(usuario_id=usuario, provento_id=id_, **valores)
        con.execute(ins.on_conflict_do_update(index_elements=["usuario_id", "provento_id"], set_=valores))

    def atualizar_provento(self, usuario: str, id_: int, tipo: str, data_pagamento: date | None) -> None:
        """Manual da pessoa: altera o registro. Automático: guarda a correção só para ela."""
        pag = data_pagamento.isoformat() if data_pagamento else None
        with self.engine.begin() as con:
            existe, dono = self._dono_provento(con, id_)
            if not existe:
                return
            if dono == usuario:
                con.execute(
                    sa.update(proventos).where(proventos.c.id == id_)
                    .values(tipo=tipo, data_pagamento=pag, atualizado_em=agora_utc().isoformat())
                )
            elif dono is None:
                self._ajustar(con, usuario, id_, tipo=tipo, data_pagamento=pag)
            else:
                raise PermissionError("provento de outra pessoa")

    def excluir_provento(self, usuario: str, id_: int) -> None:
        """Manual da pessoa: apaga. Automático: some só para ela (a fonte não o recria)."""
        with self.engine.begin() as con:
            existe, dono = self._dono_provento(con, id_)
            if not existe:
                return
            if dono == usuario:
                con.execute(sa.delete(proventos).where(proventos.c.id == id_))
            elif dono is None:
                self._ajustar(con, usuario, id_, ignorado=1)
            else:
                raise PermissionError("provento de outra pessoa")

    # ---------- Preferências de cada pessoa ----------
    def pref_ler(self, usuario: str, chave: str, padrao=None):
        with self.engine.connect() as con:
            linha = con.execute(
                sa.select(preferencias.c.valor).where(preferencias.c.usuario_id == usuario, preferencias.c.chave == chave)
            ).first()
        return json.loads(linha[0]) if linha else padrao

    def pref_gravar(self, usuario: str, chave: str, valor) -> None:
        ins = self._insert(preferencias).values(usuario_id=usuario, chave=chave, valor=json.dumps(valor))
        with self.engine.begin() as con:
            con.execute(ins.on_conflict_do_update(index_elements=["usuario_id", "chave"], set_={"valor": ins.excluded.valor}))

    # ---------- Conta ----------
    def contar_operacoes(self, usuario: str) -> int:
        with self.engine.connect() as con:
            return int(con.execute(
                sa.select(sa.func.count()).select_from(operacoes).where(operacoes.c.usuario_id == usuario)
            ).scalar_one())

    def transferir_dados(self, de: str, para: str) -> int:
        """Passa os dados de um dono para outro (ex.: do modo individual para a sua conta).
        Só acontece se o destino ainda não tiver operações. Devolve quantas operações vieram."""
        if de == para or self.contar_operacoes(para) > 0:
            return 0
        n = self.contar_operacoes(de)
        if n == 0:
            return 0
        with self.engine.begin() as con:
            con.execute(sa.delete(proventos_ajustes).where(proventos_ajustes.c.usuario_id == para))
            con.execute(sa.delete(preferencias).where(preferencias.c.usuario_id == para))
            for tabela in (operacoes, proventos, proventos_ajustes, preferencias):
                con.execute(sa.update(tabela).where(tabela.c.usuario_id == de).values(usuario_id=para))
        return n

    def excluir_dados_usuario(self, usuario: str) -> None:
        with self.engine.begin() as con:
            for tabela in (proventos_ajustes, preferencias, operacoes):
                con.execute(sa.delete(tabela).where(tabela.c.usuario_id == usuario))
            con.execute(sa.delete(proventos).where(proventos.c.usuario_id == usuario))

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
