"""Identidade fixa do servidor e valores soltos guardados no banco (tabela config_servidor).

O app guarda a IDENTIDADE do servidor, não o IP: quando a rede muda, ele procura de novo
na rede o servidor com a mesma identidade (etapa 10).
"""

from __future__ import annotations

import socket
import uuid

from sqlalchemy.orm import Session

from app.persistencia.modelos import ConfigServidor

SERVIDOR_ID = "servidor_id"
HA_UUID = "ha_uuid"


def ler(sessao: Session, chave: str) -> str | None:
    item = sessao.get(ConfigServidor, chave)
    return item.valor if item else None


def gravar(sessao: Session, chave: str, valor: str) -> None:
    item = sessao.get(ConfigServidor, chave)
    if item is None:
        sessao.add(ConfigServidor(chave=chave, valor=valor))
    else:
        item.valor = valor
    sessao.flush()


def servidor_id(sessao: Session) -> str:
    """Identidade do servidor (criada na primeira vez e nunca mais muda)."""
    atual = ler(sessao, SERVIDOR_ID)
    if atual:
        return atual
    novo = uuid.uuid4().hex
    gravar(sessao, SERVIDOR_ID, novo)
    sessao.commit()
    return novo


def nome_do_computador() -> str:
    return socket.gethostname() or "Servidor"


def ip_da_rede() -> str:
    """IP do computador na rede local (não envia nada: só escolhe a interface de saída)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()
