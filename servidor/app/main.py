"""Ponto de entrada do servidor.

Executar (na pasta "servidor", com o ambiente virtual ativo):
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.erros import registrar_tratadores
from app.api.rotas import roteador, roteador_publico
from app.api.rotas_usuario import roteador as roteador_usuario
from app.persistencia import modelos  # noqa: F401 - registra as tabelas no Base
from app.persistencia.banco import Base, SessaoLocal, engine
from app.config import obter_config
from app.persistencia.repositorio import garantir_usuario_padrao, sincronizar_dispositivos


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
    # Cria as tabelas que ainda não existem (não altera tabelas já criadas).
    Base.metadata.create_all(engine)
    cfg = obter_config()
    with SessaoLocal() as sessao:
        usuario = garantir_usuario_padrao(sessao)
        sincronizar_dispositivos(
            sessao,
            usuario.id,
            {"LUZ": cfg.ha_entidade_luz, "AR": cfg.ha_entidade_ar, "VOZ": cfg.ha_entidade_voz},
        )
    yield


app = FastAPI(
    title="Smart Home Emocional – servidor",
    version="1.0.0",
    lifespan=ciclo_de_vida,
)
registrar_tratadores(app)
app.include_router(roteador_publico)
app.include_router(roteador)
app.include_router(roteador_usuario)
