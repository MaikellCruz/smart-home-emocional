"""ClienteHomeAssistant: a única classe que conhece o endereço e o token do Home Assistant.

Usa a API REST oficial:
- GET  /api/states/<entity_id>              → estado e atributos de um aparelho
- POST /api/services/<dominio>/<servico>    → executa uma ação (ex.: light/turn_on)
- GET  /api/ e GET /api/states              → teste de conexão e lista de aparelhos (assistente)
Autenticação: cabeçalho "Authorization: Bearer <token de longa duração>".
"""

from __future__ import annotations

from typing import Any

import httpx

from app.atuadores.erros import ErroHomeAssistant


class ClienteHomeAssistant:
    def __init__(self, url: str, token: str, timeout_s: float = 10.0) -> None:
        self._http = httpx.Client(
            base_url=url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=timeout_s,
        )

    def _requisitar(self, metodo: str, caminho: str, **kwargs: Any) -> httpx.Response:
        try:
            r = self._http.request(metodo, caminho, **kwargs)
        except httpx.TimeoutException as e:
            raise ErroHomeAssistant("tempo limite excedido") from e
        except httpx.HTTPError as e:
            raise ErroHomeAssistant("Home Assistant inacessível") from e
        if r.status_code == 401:
            raise ErroHomeAssistant("token do Home Assistant inválido")
        if r.status_code == 404:
            raise ErroHomeAssistant("entidade ou serviço inexistente")
        if r.status_code >= 400:
            raise ErroHomeAssistant(f"erro {r.status_code} do Home Assistant: {r.text[:120]}")
        return r

    def verificar(self) -> None:
        """GET /api/: confirma endereço e chave (o Home Assistant responde "API running.")."""
        self._requisitar("GET", "/api/")

    def listar_estados(self) -> list[dict[str, Any]]:
        """GET /api/states: todas as entidades que o Home Assistant conhece."""
        return self._requisitar("GET", "/api/states").json()

    def obter_estado(self, entity_id: str) -> dict[str, Any]:
        dados = self._requisitar("GET", f"/api/states/{entity_id}").json()
        if dados.get("state") == "unavailable":
            raise ErroHomeAssistant("dispositivo indisponível")
        return dados

    def chamar_servico(self, dominio: str, servico: str, dados: dict[str, Any]) -> None:
        self._requisitar("POST", f"/api/services/{dominio}/{servico}", json=dados)
