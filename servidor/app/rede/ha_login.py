"""Entrar com a conta do Home Assistant (OAuth 2 / IndieAuth) — etapa 10.

Fluxo:
1. O app pede /v1/casa/ha/entrar; o servidor devolve o endereço de login do Home Assistant.
   client_id = endereço do servidor como o celular o vê (ex.: http://192.168.3.29:8000/);
   redirect_uri = /v1/casa/ha/retorno no mesmo endereço (mesmo host e porta: o Home Assistant
   aceita sem precisar buscar nada).
2. O usuário entra no Home Assistant (no navegador do celular) e autoriza.
3. O Home Assistant manda o navegador para /v1/casa/ha/retorno?code=...&state=...
4. O servidor troca o código por um acesso de 30 min e, com ele, cria uma chave de longa
   duração (comando auth/long_lived_access_token do WebSocket). Depois revoga o acesso
   temporário. A chave fica só no servidor, como se o usuário tivesse colado o token.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol
from urllib.parse import urlencode

import httpx

VALIDADE = timedelta(minutes=10)
CAMINHO_RETORNO = "/v1/casa/ha/retorno"


class ErroLoginHA(Exception):
    pass


@dataclass(frozen=True)
class PedidoLogin:
    ha_url: str
    client_id: str
    redirect_uri: str
    criado: datetime


class PedidosLogin:
    """Logins em andamento, por `state` (segredo de uso único que volta no retorno)."""

    def __init__(self) -> None:
        self._pedidos: dict[str, PedidoLogin] = {}
        self._trava = threading.Lock()

    def iniciar(self, ha_url: str, base_servidor: str) -> str:
        base = base_servidor.rstrip("/")
        client_id = base + "/"
        redirect = base + CAMINHO_RETORNO
        state = secrets.token_urlsafe(24)
        agora = datetime.now(timezone.utc)
        with self._trava:
            self._pedidos = {k: p for k, p in self._pedidos.items() if agora - p.criado < VALIDADE}
            self._pedidos[state] = PedidoLogin(ha_url.rstrip("/"), client_id, redirect, agora)
        consulta = urlencode({"client_id": client_id, "redirect_uri": redirect, "state": state})
        return f"{ha_url.rstrip('/')}/auth/authorize?{consulta}"

    def consumir(self, state: str) -> PedidoLogin | None:
        with self._trava:
            p = self._pedidos.pop(state, None)
        if p is None or datetime.now(timezone.utc) - p.criado >= VALIDADE:
            return None
        return p


pedidos_login = PedidosLogin()


class TrocaHA(Protocol):
    def obter_chave(self, ha_url: str, codigo: str, client_id: str) -> str: ...


class TrocaHAReal:
    def __init__(self, timeout_s: float = 10.0) -> None:
        self.timeout_s = timeout_s

    def obter_chave(self, ha_url: str, codigo: str, client_id: str) -> str:
        try:
            r = httpx.post(f"{ha_url}/auth/token", timeout=self.timeout_s, data={
                "grant_type": "authorization_code", "code": codigo, "client_id": client_id})
        except httpx.HTTPError as e:
            raise ErroLoginHA("Home Assistant inacessível") from e
        if r.status_code != 200:
            raise ErroLoginHA(f"o Home Assistant recusou o código ({r.status_code})")
        dados = r.json()
        acesso, renovacao = dados.get("access_token"), dados.get("refresh_token")
        if not acesso:
            raise ErroLoginHA("resposta sem access_token")
        try:
            chave = asyncio.run(_criar_chave_longa(ha_url, acesso, self.timeout_s))
        finally:
            if renovacao:  # o acesso temporário não é mais necessário
                try:
                    httpx.post(f"{ha_url}/auth/revoke", data={"token": renovacao},
                               timeout=self.timeout_s)
                except httpx.HTTPError:
                    pass
        return chave


async def _criar_chave_longa(ha_url: str, acesso: str, timeout_s: float) -> str:
    try:
        import websockets
    except ImportError as e:
        raise ErroLoginHA("biblioteca websockets ausente (pip install -r requirements.txt)") from e
    ws_url = ("wss://" + ha_url[8:] if ha_url.startswith("https://")
              else "ws://" + ha_url.removeprefix("http://")) + "/api/websocket"

    async def receber(ws):
        return json.loads(await asyncio.wait_for(ws.recv(), timeout_s))

    try:
        async with websockets.connect(ws_url, open_timeout=timeout_s) as ws:
            await receber(ws)  # auth_required
            await ws.send(json.dumps({"type": "auth", "access_token": acesso}))
            if (await receber(ws)).get("type") != "auth_ok":
                raise ErroLoginHA("o Home Assistant recusou o acesso")
            nome = f"Smart Home Emocional {datetime.now():%d/%m/%Y %H:%M}"  # nome deve ser único
            await ws.send(json.dumps({"id": 1, "type": "auth/long_lived_access_token",
                                      "client_name": nome, "lifespan": 3650}))
            r = await receber(ws)
    except ErroLoginHA:
        raise
    except Exception as e:  # noqa: BLE001
        raise ErroLoginHA(f"falha no WebSocket do Home Assistant: {e}") from e
    if not r.get("success") or not isinstance(r.get("result"), str):
        raise ErroLoginHA("o Home Assistant não criou a chave de acesso")
    return r["result"]
