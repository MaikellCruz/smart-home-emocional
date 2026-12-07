"""Ambiente: o que o servidor usa para agir no mundo (Home Assistant, clima, gerenciador).

As rotas recebem o Ambiente por dependência do FastAPI; os testes trocam por simulados.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.atuadores.atuadores import Atuador, criar_atuador
from app.atuadores.gerenciador import GerenciadorAtuadores
from app.atuadores.interface import ClienteHA
from app.config import obter_config


class FonteClima(Protocol):
    def temperatura_atual(self) -> float: ...


@dataclass
class Ambiente:
    ha: ClienteHA | None
    clima: FonteClima | None
    gerenciador: GerenciadorAtuadores

    def atuador(self, tipo: str, entity_id: str) -> Atuador | None:
        return criar_atuador(tipo, self.ha, entity_id) if self.ha else None


@lru_cache
def _ambiente_padrao() -> Ambiente:
    from app.atuadores.cliente_ha import ClienteHomeAssistant
    from app.clima.cliente import ClienteClima

    cfg = obter_config()
    ha = (
        ClienteHomeAssistant(cfg.ha_url, cfg.ha_token, cfg.ha_timeout_s)
        if cfg.ha_url and cfg.ha_token
        else None
    )
    return Ambiente(
        ha=ha,
        clima=ClienteClima(cfg.latitude, cfg.longitude),
        gerenciador=GerenciadorAtuadores(timeout_s=2.5 * cfg.ha_timeout_s),
    )


def usar_ha_salvo(url: str, token: str) -> None:
    """Na partida do servidor: usa o Home Assistant configurado pelo app no lugar do .env."""
    from app.atuadores.cliente_ha import ClienteHomeAssistant

    _ambiente_padrao().ha = ClienteHomeAssistant(url, token, obter_config().ha_timeout_s)


def obter_ambiente() -> Ambiente:
    """Dependência do FastAPI (substituída nos testes)."""
    return _ambiente_padrao()
