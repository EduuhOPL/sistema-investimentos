import os
import sys
from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from investe.config import carregar_regras_impostos  # noqa: E402
from investe.db import Banco, meta, normalizar_url  # noqa: E402

# Para testar também com Postgres: TEST_PG_URL=postgresql://usuario@host:porta/banco
PG_URL = os.environ.get("TEST_PG_URL")


def banco_postgres_limpo() -> Banco:
    eng = sa.create_engine(normalizar_url(PG_URL))
    meta.drop_all(eng)
    eng.dispose()
    return Banco(PG_URL)


@pytest.fixture
def regras():
    return carregar_regras_impostos()


@pytest.fixture(params=["sqlite", "postgres"])
def banco(request, tmp_path):
    if request.param == "sqlite":
        b = Banco(tmp_path / "teste.db")
        yield b
        b.engine.dispose()
        return
    if not PG_URL:
        pytest.skip("defina TEST_PG_URL para testar com Postgres")
    b = banco_postgres_limpo()
    yield b
    b.engine.dispose()


@pytest.fixture
def hoje():
    return date(2026, 10, 23)
