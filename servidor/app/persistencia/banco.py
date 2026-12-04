"""Conexão com o PostgreSQL e sessão por requisição."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import obter_config


class Base(DeclarativeBase):
    """Base de todos os modelos ORM."""


engine = create_engine(obter_config().database_url, pool_pre_ping=True)
SessaoLocal = sessionmaker(bind=engine, expire_on_commit=False)


def obter_sessao() -> Iterator[Session]:
    """Dependência do FastAPI: abre uma sessão e a fecha ao fim da requisição."""
    with SessaoLocal() as sessao:
        yield sessao
