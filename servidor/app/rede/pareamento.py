"""Código de 6 dígitos para conectar o celular (etapa 10).

A página do servidor (só no próprio computador) mostra o código; o app digita e recebe o que
antes vinha no código QR. O código vale 5 minutos e uma única vez. Depois de 5 erros seguidos
o pareamento fica parado por 1 minuto: adivinhar 1 entre 1 milhão leva meses.
"""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

VALIDADE = timedelta(minutes=5)
MAX_ERROS = 5
PAUSA = timedelta(minutes=1)


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _gerar() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class CodigoPareamento:
    def __init__(self, relogio: Callable[[], datetime] = _agora,
                 gerar: Callable[[], str] = _gerar) -> None:
        self._relogio = relogio
        self._gerar = gerar
        self._trava = threading.Lock()
        self._codigo = ""
        self._expira = datetime.min.replace(tzinfo=timezone.utc)
        self._erros = 0
        self.parado_ate: datetime | None = None

    def _novo(self, agora: datetime) -> None:
        self._codigo = self._gerar()
        self._expira = agora + VALIDADE

    def atual(self) -> tuple[str, datetime]:
        """Código em vigor e quando expira (gera outro se o anterior venceu)."""
        with self._trava:
            agora = self._relogio()
            if agora >= self._expira:
                self._novo(agora)
            return self._codigo, self._expira

    def parado(self) -> bool:
        return self.parado_ate is not None and self._relogio() < self.parado_ate

    def conferir(self, codigo: str) -> bool:
        """True uma única vez para o código certo. Código usado ou vencido deixa de valer."""
        digitos = "".join(c for c in codigo if c.isdigit())
        with self._trava:
            agora = self._relogio()
            if self.parado_ate is not None and agora < self.parado_ate:
                return False
            if agora >= self._expira or not self._codigo:
                self._novo(agora)
                return False
            if secrets.compare_digest(digitos, self._codigo):
                self._erros = 0
                self._novo(agora)  # uso único: já troca
                return True
            self._erros += 1
            if self._erros >= MAX_ERROS:
                self._erros = 0
                self.parado_ate = agora + PAUSA
                self._novo(agora)
            return False


codigo_do_servidor = CodigoPareamento()
