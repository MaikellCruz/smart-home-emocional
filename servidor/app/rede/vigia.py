"""Reencontra o Home Assistant quando o IP dele muda (troca de rede) — etapa 10.

O servidor guarda o uuid do Home Assistant (anunciado por ele na rede). Se o endereço salvo
parar de responder, procura na rede o Home Assistant com o mesmo uuid, testa com a mesma chave
e, se responder, grava o endereço novo. Ninguém precisa digitar nada.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.atuadores.erros import ErroHomeAssistant
from app.atuadores.interface import ClienteHA
from app.persistencia.modelos import ConfigCasa
from app.rede import identidade
from app.rede.descoberta_ha import HAEncontrado, ProcuradorHA

log = logging.getLogger(__name__)

INTERVALO_S = 60


def lembrar_uuid(sessao: Session, url: str, achados: list[HAEncontrado]) -> str | None:
    """Guarda o uuid do Home Assistant que está no endereço `url` (se ele estiver na lista)."""
    host = urlparse(url).hostname
    for a in achados:
        if a.uuid and (a.host == host or a.url.rstrip("/") == url.rstrip("/")):
            identidade.gravar(sessao, identidade.HA_UUID, a.uuid)
            return a.uuid
    return None


def reencontrar_ha(
    sessao: Session,
    usuario_id: int,
    procurador: ProcuradorHA,
    fabrica: Callable[[str, str], ClienteHA],
) -> tuple[str, ClienteHA] | None:
    """Procura o Home Assistant salvo num endereço novo. Devolve (url, cliente) ou None.

    Só troca para um Home Assistant com o mesmo uuid; sem uuid salvo, só se houver um único
    na rede. Não faz commit.
    """
    casa = sessao.get(ConfigCasa, usuario_id)
    if casa is None or not casa.ha_url or not casa.ha_token:
        return None
    uuid = identidade.ler(sessao, identidade.HA_UUID)
    achados = procurador.procurar()
    if uuid:
        candidatos = [a for a in achados if a.uuid == uuid]
    else:
        candidatos = achados if len(achados) == 1 else []
    for a in candidatos:
        cliente = fabrica(a.url, casa.ha_token)
        try:
            cliente.verificar()
        except ErroHomeAssistant:
            continue
        casa.ha_url = a.url
        casa.atualizado_em = datetime.now(timezone.utc)
        if a.uuid:
            identidade.gravar(sessao, identidade.HA_UUID, a.uuid)
        log.info("Home Assistant reencontrado em %s", a.url)
        return a.url, cliente
    return None


class VigiaHA:
    """A cada minuto confere o Home Assistant; se não responder, tenta reencontrar."""

    def __init__(self, ciclo: Callable[[], None]) -> None:
        self._ciclo = ciclo
        self._parar = threading.Event()

    def iniciar(self) -> None:
        threading.Thread(target=self._laco, name="vigia-ha", daemon=True).start()

    def parar(self) -> None:
        self._parar.set()

    def _laco(self) -> None:
        self._parar.wait(10)  # deixa o servidor terminar de subir
        while not self._parar.is_set():
            try:
                self._ciclo()
            except Exception as e:  # noqa: BLE001 - a vigia nunca derruba o servidor
                log.warning("Vigia do Home Assistant: %s", e)
            self._parar.wait(INTERVALO_S)
