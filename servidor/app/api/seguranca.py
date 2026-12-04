"""Autenticação por token (Authorization: Bearer <token>)."""

import secrets

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.erros import ErroApi
from app.config import obter_config

_esquema_bearer = HTTPBearer(auto_error=False)


def exigir_token(
    credenciais: HTTPAuthorizationCredentials | None = Depends(_esquema_bearer),
) -> None:
    token_esperado = obter_config().api_token
    if credenciais is None or not secrets.compare_digest(
        credenciais.credentials.encode(), token_esperado.encode()
    ):
        raise ErroApi(401, "NAO_AUTORIZADO", "Token ausente ou inválido.")
