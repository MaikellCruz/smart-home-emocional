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
from app.api.rotas_casa import roteador_casa
from app.api.rotas_rede import roteador_rede, roteador_rede_auth
from app.api.rotas_conta import roteador_conta
from app.persistencia import modelos  # noqa: F401 - registra as tabelas no Base
from app.persistencia.banco import Base, SessaoLocal, engine
from app.config import obter_config
from app.persistencia.modelos import ConfigCasa
from app.persistencia.repositorio import garantir_usuario_padrao, sincronizar_dispositivos
from app.servicos.ambiente import usar_ha_salvo
from app.rede import identidade
from app.rede.anuncio import AnuncioRede
from app.rede.vigia import VigiaHA


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
    # Cria as tabelas que ainda não existem (não altera tabelas já criadas).
    Base.metadata.create_all(engine)
    cfg = obter_config()
    with SessaoLocal() as sessao:
        usuario = garantir_usuario_padrao(sessao)
        casa = sessao.get(ConfigCasa, usuario.id)
        # aparelhos escolhidos no app valem mais que o .env
        if casa is None or not casa.aparelhos_pelo_app:
            sincronizar_dispositivos(
                sessao,
                usuario.id,
                {"LUZ": cfg.ha_entidade_luz, "AR": cfg.ha_entidade_ar, "VOZ": cfg.ha_entidade_voz},
            )
        if casa is not None and casa.ha_url and casa.ha_token:
            usar_ha_salvo(casa.ha_url, casa.ha_token)
        sid = identidade.servidor_id(sessao)

    # Etapa 10: anuncia o servidor na rede e vigia o Home Assistant (troca de rede)
    anuncio, vigia = None, None
    if cfg.anunciar_na_rede:
        anuncio = AnuncioRede(sid, identidade.nome_do_computador(), cfg.porta)
        anuncio.iniciar()
        vigia = VigiaHA(_ciclo_vigia)
        vigia.iniciar()
    yield
    if anuncio:
        anuncio.parar()
    if vigia:
        vigia.parar()


_uuid_tentado_em = 0.0


def _ciclo_vigia() -> None:
    """Confere o Home Assistant salvo; se parou de responder, procura na rede (IP mudou)."""
    global _uuid_tentado_em
    import time

    from sqlalchemy import select

    from app.api.rotas_casa import _fabrica_padrao
    from app.atuadores.erros import ErroHomeAssistant
    from app.persistencia.modelos import Usuario
    from app.rede.descoberta_ha import ProcuradorZeroconf
    from app.rede.vigia import lembrar_uuid, reencontrar_ha
    from app.servicos.ambiente import obter_ambiente

    amb = obter_ambiente()
    with SessaoLocal() as s:
        usuario = s.scalars(select(Usuario).order_by(Usuario.id)).first()
        casa = s.get(ConfigCasa, usuario.id) if usuario else None
        if casa is None or not casa.ha_url or not casa.ha_token:
            return
        procurador = ProcuradorZeroconf()
        if amb.ha is not None:
            try:
                amb.ha.verificar()
                # funcionando: aproveita para guardar o uuid (no máximo 1 vez por hora)
                if not identidade.ler(s, identidade.HA_UUID) and time.time() - _uuid_tentado_em > 3600:
                    _uuid_tentado_em = time.time()
                    if lembrar_uuid(s, casa.ha_url, procurador.procurar()):
                        s.commit()
                return
            except ErroHomeAssistant:
                pass
        achado = reencontrar_ha(s, usuario.id, procurador, _fabrica_padrao)
        if achado is not None:
            s.commit()
            amb.ha = achado[1]


app = FastAPI(
    title="Smart Home Emocional – servidor",
    version="1.0.0",
    lifespan=ciclo_de_vida,
)
registrar_tratadores(app)
app.include_router(roteador_publico)
app.include_router(roteador)
app.include_router(roteador_usuario)
app.include_router(roteador_casa)
app.include_router(roteador_rede)
app.include_router(roteador_rede_auth)
app.include_router(roteador_conta)
