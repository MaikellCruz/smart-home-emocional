"""Autenticação (Authorization: Bearer <token>).

- Antes de existir uma conta (instalação): vale o API_TOKEN do .env, que o app recebe pelo
  código QR do servidor. Ele serve para configurar e para criar a primeira conta.
- Depois que a conta existe: só valem tokens de SESSÃO, obtidos ao entrar com e-mail e senha.
  O API_TOKEN deixa de liberar qualquer dado.
"""

import secrets
from datetime import datetime, timezone

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.api.erros import ErroApi
from app.config import obter_config
from app.persistencia import contas
from app.persistencia.banco import obter_sessao
from app.persistencia.modelos import SessaoApp

_esquema_bearer = HTTPBearer(auto_error=False)


def _token_da_instalacao(token: str) -> bool:
    return secrets.compare_digest(token.encode(), obter_config().api_token.encode())


def exigir_token(
    credenciais: HTTPAuthorizationCredentials | None = Depends(_esquema_bearer),
    sessao: Session = Depends(obter_sessao),
) -> None:
    if credenciais is None:
        raise ErroApi(401, "NAO_AUTORIZADO", "Token ausente ou inválido.")
    token = credenciais.credentials
    if not contas.existe_conta(sessao):
        if not _token_da_instalacao(token):
            raise ErroApi(401, "NAO_AUTORIZADO", "Token ausente ou inválido.")
        return
    sessao_atual(credenciais, sessao)


def sessao_atual(
    credenciais: HTTPAuthorizationCredentials | None = Depends(_esquema_bearer),
    sessao: Session = Depends(obter_sessao),
) -> SessaoApp:
    """Exige uma sessão de login válida (rotas de conta)."""
    if credenciais is None:
        raise ErroApi(401, "SESSAO_INVALIDA", "Entre com seu e-mail e senha.")
    agora = datetime.now(timezone.utc)
    s = contas.sessao_valida(sessao, credenciais.credentials, agora)
    if s is None:
        raise ErroApi(401, "SESSAO_INVALIDA", "Sua sessão terminou. Entre de novo com seu e-mail e senha.")
    if contas.renovar(s, agora, obter_config().sessao_dias):
        sessao.commit()
    return s


def exigir_token_da_instalacao(
    credenciais: HTTPAuthorizationCredentials | None = Depends(_esquema_bearer),
) -> None:
    """Só para criar a primeira conta: exige o código de acesso do servidor (API_TOKEN)."""
    if credenciais is None or not _token_da_instalacao(credenciais.credentials):
        raise ErroApi(401, "NAO_AUTORIZADO", "Código de acesso do servidor inválido.")
