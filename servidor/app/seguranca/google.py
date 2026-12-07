"""Verificação do token de identidade do Google (recuperação de senha).

O app obtém o token pelo Credential Manager do Android e o envia ao servidor. O servidor
pede ao próprio Google para validar a assinatura (endpoint tokeninfo) e ainda confere:
- aud: precisa ser o ID de cliente Web configurado em GOOGLE_CLIENT_ID;
- iss: accounts.google.com;
- exp: não expirado; email_verified: verdadeiro.
Precisa de internet no servidor só nesse momento. Login com senha não depende do Google.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

import httpx

URL_TOKENINFO = "https://oauth2.googleapis.com/tokeninfo"
EMISSORES = {"accounts.google.com", "https://accounts.google.com"}


class ErroGoogle(Exception):
    pass


@dataclass
class IdentidadeGoogle:
    sub: str  # identificador fixo da conta Google
    email: str


class VerificadorGoogle(Protocol):
    def verificar(self, id_token: str) -> IdentidadeGoogle: ...


class VerificadorTokeninfo:
    def __init__(self, client_id: str, timeout_s: float = 10.0) -> None:
        self.client_id = client_id
        self.timeout_s = timeout_s

    def verificar(self, id_token: str) -> IdentidadeGoogle:
        try:
            r = httpx.get(URL_TOKENINFO, params={"id_token": id_token}, timeout=self.timeout_s)
        except httpx.HTTPError as e:
            raise ErroGoogle("sem conexão com o Google") from e
        if r.status_code != 200:
            raise ErroGoogle("token do Google inválido")
        return validar_campos(r.json(), self.client_id)


def validar_campos(dados: dict, client_id: str, agora: float | None = None) -> IdentidadeGoogle:
    agora = time.time() if agora is None else agora
    if dados.get("aud") != client_id:
        raise ErroGoogle("token emitido para outro aplicativo")
    if dados.get("iss") not in EMISSORES:
        raise ErroGoogle("emissor desconhecido")
    if float(dados.get("exp", 0)) < agora:
        raise ErroGoogle("token expirado")
    if str(dados.get("email_verified", "")).lower() != "true":
        raise ErroGoogle("e-mail do Google não verificado")
    if not dados.get("sub"):
        raise ErroGoogle("token sem identificador")
    return IdentidadeGoogle(sub=str(dados["sub"]), email=str(dados.get("email", "")))
