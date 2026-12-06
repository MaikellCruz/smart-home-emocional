"""GerenciadorAtuadores: executa e restaura aparelhos em paralelo, isolando falhas (RNF07)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TempoEsgotado
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.atuadores.atuadores import Atuador
from app.atuadores.erros import ErroHomeAssistant

SUCESSO, FALHA, IGNORADA = "SUCESSO", "FALHA", "IGNORADA"


def _agora() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Tarefa:
    tipo: str
    atuador: Atuador
    parametros: dict[str, Any]
    capturar: bool  # capturar o estado antes (primeira ação no aparelho no episódio)


@dataclass
class ItemRestauracao:
    tipo: str
    atuador: Atuador
    snapshot: dict[str, Any]
    parametros_comandados: dict[str, Any]


@dataclass
class Execucao:
    tipo: str
    status: str
    solicitada_em: datetime
    concluida_em: datetime
    erro: str | None = None
    motivo: str | None = None
    snapshot: dict[str, Any] | None = None


class GerenciadorAtuadores:
    def __init__(self, timeout_s: float = 25.0, max_paralelo: int = 4) -> None:
        # timeout_s limita cada aparelho por inteiro (cada chamada HTTP já tem seu limite).
        self.timeout_s = timeout_s
        self.max_paralelo = max_paralelo

    def _em_paralelo(self, funcoes: list[tuple[str, Any]]) -> list[Execucao]:
        if not funcoes:
            return []
        inicio = _agora()
        pool = ThreadPoolExecutor(max_workers=self.max_paralelo)
        try:
            futuros = [(tipo, pool.submit(f)) for tipo, f in funcoes]
            resultados = []
            for tipo, fut in futuros:
                try:
                    resultados.append(fut.result(timeout=self.timeout_s))
                except TempoEsgotado:
                    resultados.append(
                        Execucao(tipo, FALHA, inicio, _agora(), erro="tempo limite excedido")
                    )
            return resultados
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _executar_uma(t: Tarefa) -> Execucao:
        ini = _agora()
        snapshot = None
        try:
            if t.capturar:
                snapshot = t.atuador.capturar_estado()
            t.atuador.executar(t.parametros)
            return Execucao(t.tipo, SUCESSO, ini, _agora(), snapshot=snapshot)
        except ErroHomeAssistant as e:
            return Execucao(t.tipo, FALHA, ini, _agora(), erro=str(e), snapshot=snapshot)
        except Exception as e:  # noqa: BLE001 - nenhuma falha de um aparelho derruba os outros
            return Execucao(t.tipo, FALHA, ini, _agora(), erro=f"erro inesperado: {e}",
                            snapshot=snapshot)

    @staticmethod
    def _restaurar_um(item: ItemRestauracao) -> Execucao:
        ini = _agora()
        try:
            atual = item.atuador.capturar_estado()
            # Alteração manual = o aparelho não está nem como o sistema deixou nem como
            # estava antes. Se ainda aparece como antes, é atraso da nuvem (LG ThinQ, Tuya)
            # em refletir o comando: restaura mesmo assim, para garantir o estado original.
            if not item.atuador.corresponde(atual, item.parametros_comandados) and \
                    not item.atuador.igual_ao_snapshot(atual, item.snapshot):
                return Execucao(item.tipo, IGNORADA, ini, _agora(),
                                motivo="aparelho alterado manualmente; mantido como está")
            item.atuador.restaurar(item.snapshot)
            return Execucao(item.tipo, SUCESSO, ini, _agora(), motivo="ambiente restaurado")
        except ErroHomeAssistant as e:
            return Execucao(item.tipo, FALHA, ini, _agora(), erro=str(e))
        except Exception as e:  # noqa: BLE001
            return Execucao(item.tipo, FALHA, ini, _agora(), erro=f"erro inesperado: {e}")

    def executar(self, tarefas: list[Tarefa]) -> list[Execucao]:
        return self._em_paralelo([(t.tipo, lambda t=t: self._executar_uma(t)) for t in tarefas])

    def restaurar(self, itens: list[ItemRestauracao]) -> list[Execucao]:
        return self._em_paralelo([(i.tipo, lambda i=i: self._restaurar_um(i)) for i in itens])
