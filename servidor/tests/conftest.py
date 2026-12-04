"""Configuração dos testes: usam SEMPRE o banco de teste (DATABASE_URL_TESTE)."""

import os

import pytest

from app.config import Settings

_cfg = Settings()
if not _cfg.database_url_teste:
    raise RuntimeError("Defina DATABASE_URL_TESTE no arquivo .env antes de rodar os testes.")
if "teste" not in _cfg.database_url_teste:
    raise RuntimeError("Por segurança, o nome do banco de teste deve conter 'teste'.")

# Precisa acontecer ANTES de importar o app: o banco é escolhido na importação.
os.environ["DATABASE_URL"] = _cfg.database_url_teste

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.persistencia.banco import Base, engine  # noqa: E402

TOKEN = _cfg.api_token


@pytest.fixture
def cliente():
    """Banco de teste limpo a cada teste; o app cria as tabelas e o usuário ao iniciar."""
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def cab():
    """Cabeçalho com o token correto."""
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def com_consentimento(cliente, cab):
    r = cliente.post("/v1/consentimento", json={"aceito": True}, headers=cab)
    assert r.status_code == 200
    return cliente
