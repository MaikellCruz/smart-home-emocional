"""Configuração dos testes: usam SEMPRE o banco de teste e um Home Assistant simulado."""

import os

import pytest

from app.config import Settings

_cfg = Settings()
if not _cfg.database_url_teste:
    raise RuntimeError("Defina DATABASE_URL_TESTE no arquivo .env antes de rodar os testes.")
if "teste" not in _cfg.database_url_teste:
    raise RuntimeError("Por segurança, o nome do banco de teste deve conter 'teste'.")

# Precisa acontecer ANTES de importar o app: o banco e os aparelhos são lidos na importação.
os.environ["DATABASE_URL"] = _cfg.database_url_teste
os.environ["HA_ENTIDADE_LUZ"] = "light.teste"
os.environ["HA_ENTIDADE_AR"] = "climate.teste"
os.environ["HA_ENTIDADE_VOZ"] = ""  # sem Echo Dot, como hoje no projeto
os.environ["MODO_DEMONSTRACAO"] = "false"  # os testes ligam o modo demo só quando precisam
os.environ["ATRASO_MAX_ACAO_MIN"] = "0"  # as amostras dos testes são de 8 h atrás
os.environ["ANUNCIAR_NA_REDE"] = "false"  # sem mDNS nem vigia de rede nos testes
os.environ["GOOGLE_CLIENT_ID"] = "cliente-teste.apps.googleusercontent.com"  # Google simulado nos testes

from fastapi.testclient import TestClient  # noqa: E402

from app.atuadores.gerenciador import GerenciadorAtuadores  # noqa: E402
from app.main import app  # noqa: E402
from app.persistencia.banco import Base, engine  # noqa: E402
from app.servicos.ambiente import Ambiente, obter_ambiente  # noqa: E402
from tests.ajudantes import calibrar, enviar  # noqa: E402
from tests.fakes import ClimaSimulado, HASimulado  # noqa: E402
from app.atuadores.atuadores import AtuadorArCondicionado  # noqa: E402

AtuadorArCondicionado.ESPERA_ATUALIZACAO_S = 0  # nos testes não há nuvem para esperar

TOKEN = _cfg.api_token


@pytest.fixture(autouse=True)
def ambiente():
    """Nenhum teste fala com o Home Assistant real nem com a API de clima."""
    amb = Ambiente(ha=HASimulado(), clima=ClimaSimulado(25.0),
                   gerenciador=GerenciadorAtuadores(timeout_s=5))
    app.dependency_overrides[obter_ambiente] = lambda: amb
    yield amb
    app.dependency_overrides.pop(obter_ambiente, None)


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


@pytest.fixture
def calibrado(com_consentimento, cab):
    """12 janelas de repouso (69, 70, 71 bpm) → mu = 70; sigma pequeno, então vale sigma_min = 3."""
    enviar(com_consentimento, cab, [(i, 69 + i % 3) for i in range(12)])
    r = calibrar(com_consentimento, cab)
    assert r.status_code == 200, r.text
    return com_consentimento
