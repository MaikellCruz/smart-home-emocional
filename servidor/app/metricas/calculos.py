"""Cálculos das métricas do TCC (seção 12.1 da especificação), sem banco nem rede.

Separado do script (scripts/metricas.py) para ser testado com dados prontos.
Tempos em segundos; o relatório converte para minutos quando faz sentido.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Resumo:
    n: int
    mediana: float | None
    p90: float | None
    minimo: float | None
    maximo: float | None


def resumir(valores: list[float]) -> Resumo:
    """Mediana e percentil 90 (interpolação linear entre as posições, método 'inclusive')."""
    v = sorted(valores)
    if not v:
        return Resumo(0, None, None, None, None)
    p90 = v[0] if len(v) == 1 else statistics.quantiles(v, n=10, method="inclusive")[8]
    return Resumo(len(v), statistics.median(v), p90, v[0], v[-1])


def inicio_janela(t: datetime, janela_min: int) -> datetime:
    seg = janela_min * 60
    epoca = int(t.timestamp())
    return datetime.fromtimestamp(epoca - epoca % seg, tz=t.tzinfo)


@dataclass(frozen=True)
class Cobertura:
    janelas_esperadas: int
    janelas_com_amostra: int
    lacunas: list[tuple[datetime, datetime]]  # períodos sem nenhuma amostra (≥ limite)

    @property
    def taxa(self) -> float | None:
        return None if self.janelas_esperadas == 0 else self.janelas_com_amostra / self.janelas_esperadas


def cobertura(momentos: list[datetime], janela_min: int = 10,
              lacuna_min: int = 30) -> Cobertura:
    """T01: das janelas entre a primeira e a última amostra, quantas tiveram ao menos uma.

    Lacunas são intervalos sem amostra de pelo menos `lacuna_min` minutos (ex.: relógio fora
    do pulso, Haylou Fun sem sincronizar).
    """
    if not momentos:
        return Cobertura(0, 0, [])
    m = sorted(momentos)
    primeira = inicio_janela(m[0], janela_min)
    ultima = inicio_janela(m[-1], janela_min)
    esperadas = int((ultima - primeira).total_seconds() // (janela_min * 60)) + 1
    com_amostra = len({inicio_janela(t, janela_min) for t in m})
    lacunas = [(a, b) for a, b in zip(m, m[1:]) if b - a >= timedelta(minutes=lacuna_min)]
    return Cobertura(esperadas, com_amostra, lacunas)


@dataclass(frozen=True)
class Matriz:
    """Matriz de confusão: 'real' é o autorrelato; 'previsto' é o estado das regras."""

    vp: int
    fp: int
    vn: int
    fn: int

    @property
    def n(self) -> int:
        return self.vp + self.fp + self.vn + self.fn

    @property
    def sensibilidade(self) -> float | None:
        return None if self.vp + self.fn == 0 else self.vp / (self.vp + self.fn)

    @property
    def especificidade(self) -> float | None:
        return None if self.vn + self.fp == 0 else self.vn / (self.vn + self.fp)

    @property
    def acuracia(self) -> float | None:
        return None if self.n == 0 else (self.vp + self.vn) / self.n


def matriz(pares: list[tuple[bool, bool]]) -> Matriz:
    """pares: (real_estressado, previsto_estressado)."""
    vp = sum(1 for r, p in pares if r and p)
    fp = sum(1 for r, p in pares if not r and p)
    vn = sum(1 for r, p in pares if not r and not p)
    fn = sum(1 for r, p in pares if r and not p)
    return Matriz(vp, fp, vn, fn)


def previsto_estressado(estado: str) -> bool:
    return estado in ("LEVE", "ELEVADO")


@dataclass(frozen=True)
class Trechos:
    """T05: tempos (s) de um episódio, do batimento medido até o aparelho agir."""

    medicao_ate_servidor: float   # relógio → Haylou Fun → Health Connect → app → servidor
    servidor_ate_decisao: float   # chegada da amostra → avaliação da janela
    decisao_ate_comando: float    # avaliação → pedido ao Home Assistant
    execucao: float               # pedido → aparelho confirmou
    total: float


def trechos(momento: datetime, recebido_em: datetime, avaliado_em: datetime,
            solicitada_em: datetime, concluida_em: datetime) -> Trechos:
    s = lambda a, b: max(0.0, (b - a).total_seconds())  # noqa: E731 - relógios podem diferir ms
    return Trechos(s(momento, recebido_em), s(recebido_em, avaliado_em),
                   s(avaliado_em, solicitada_em), s(solicitada_em, concluida_em),
                   s(momento, concluida_em))


def fmt_min(seg: float | None) -> str:
    return "—" if seg is None else f"{seg / 60:.1f}".replace(".", ",")


def fmt_seg(seg: float | None) -> str:
    return "—" if seg is None else f"{seg:.2f}".replace(".", ",")


def fmt_pct(x: float | None) -> str:
    return "—" if x is None else f"{100 * x:.1f}%".replace(".", ",")
