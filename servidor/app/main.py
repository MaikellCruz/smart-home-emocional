"""Ponto de entrada do servidor.

Executar (na pasta "servidor", com o ambiente virtual ativo):
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.erros import registrar_tratadores
from app.api.rotas import roteador, roteador_publico
from app.persistencia import modelos  # noqa: F401 - registra as tabelas no Base
from app.persistencia.banco import Base, SessaoLocal, engine
from app.persistencia.repositorio import garantir_usuario_padrao


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
    # Cria as tabelas que ainda não existem (não altera tabelas já criadas).
    Base.metadata.create_all(engine)
    with SessaoLocal() as sessao:
        garantir_usuario_padrao(sessao)
    yield


app = FastAPI(
    title="Smart Home Emocional – servidor",
    version="0.1.0",
    lifespan=ciclo_de_vida,
)
registrar_tratadores(app)
app.include_router(roteador_publico)
app.include_router(roteador)
