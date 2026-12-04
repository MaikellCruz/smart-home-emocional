"""Montagem das janelas de análise e cálculo da linha de base (sem banco)."""

from __future__ import annotations

import statistics
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.inferencia.regras import Janela, RegrasConfig


def inicio_da_janela(momento: datetime, janela_min: int) -> datetime:
    """Janelas fixas alinhadas ao relógio (14:00, 14:10, 14:20... para 10 min), em UTC."""
    seg = janela_min * 60
    epoca = int(momento.timestamp())
    return datetime.fromtimestamp(epoca - epoca % seg, tz=timezone.utc)


def montar_janelas(
    amostras: Iterable[tuple[datetime, int, int]], janela_min: int
) -> list[Janela]:
    """Agrupa amostras (momento, fc_bpm, passos) em janelas, em ordem de tempo.

    fc_media é a média da FC da janela; passos é a soma dos passos das amostras
    (o app já associa a cada amostra os passos do intervalo que a contém).
    """
    grupos: dict[datetime, list[tuple[int, int]]] = {}
    for momento, fc, passos in amostras:
        grupos.setdefault(inicio_da_janela(momento, janela_min), []).append((fc, passos))
    dur = timedelta(minutes=janela_min)
    return [
        Janela(
            inicio=ini,
            fim=ini + dur,
            fc_media=statistics.fmean(fc for fc, _ in itens),
            passos=sum(p for _, p in itens),
            qtd_amostras=len(itens),
        )
        for ini, itens in sorted(grupos.items())
    ]


class CalibracaoInsuficiente(Exception):
    def __init__(self, codigo: str, mensagem: str, validas: int, descartadas: int) -> None:
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem
        self.validas = validas
        self.descartadas = descartadas


@dataclass(frozen=True)
class ResultadoCalibracao:
    mu: float
    sigma: float
    n_janelas: int
    descartadas: int


def calcular_linha_base(janelas: list[Janela], regras: RegrasConfig) -> ResultadoCalibracao:
    """Calcula mu e sigma da FC em repouso a partir das janelas de um período.

    Válida = janela com amostras suficientes e sem esforço físico (passos <= max_passos).
    Exige `min_janelas_calibracao` janelas válidas (12 ≈ 2 h com o relógio usado)
    e recusa o período se a maioria das janelas foi descartada por movimento.
    """
    validas = [
        j for j in janelas
        if j.qtd_amostras >= regras.min_amostras and j.passos <= regras.max_passos
    ]
    descartadas = len(janelas) - len(validas)
    if descartadas > len(validas):
        raise CalibracaoInsuficiente(
            "MOVIMENTO_EXCESSIVO",
            "A maioria das janelas do período teve movimento. Escolha um período de repouso.",
            len(validas), descartadas,
        )
    if len(validas) < regras.min_janelas_calibracao:
        raise CalibracaoInsuficiente(
            "CALIBRACAO_INSUFICIENTE",
            f"São necessárias pelo menos {regras.min_janelas_calibracao} janelas válidas "
            f"em repouso; o período tem {len(validas)}.",
            len(validas), descartadas,
        )
    medias = [j.fc_media for j in validas]
    return ResultadoCalibracao(
        mu=statistics.fmean(medias),
        sigma=statistics.stdev(medias),
        n_janelas=len(validas),
        descartadas=descartadas,
    )
