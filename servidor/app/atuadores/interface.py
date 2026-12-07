"""Interface do cliente do Home Assistant usada pelos atuadores (sem dependências externas)."""

from __future__ import annotations

from typing import Any, Protocol


class ClienteHA(Protocol):
    """Implementada por ClienteHomeAssistant (real) e pelo simulado dos testes."""

    def obter_estado(self, entity_id: str) -> dict[str, Any]: ...

    def chamar_servico(self, dominio: str, servico: str, dados: dict[str, Any]) -> None: ...

    def verificar(self) -> None: ...

    def listar_estados(self) -> list[dict[str, Any]]: ...
