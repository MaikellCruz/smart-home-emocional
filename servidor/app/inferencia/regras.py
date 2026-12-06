"""Núcleo de inferência por regras (seção 6 da especificação; Figura 13 do TCC).

Este módulo não depende do banco nem da web: só da biblioteca padrão.
A lógica da MaquinaDeEstados reproduz exatamente a função `passo` de
`simulacao_regras.py`, usada para gerar os resultados do TCC
(o teste `test_equivalencia_com_a_simulacao` garante isso).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

NORMAL, LEVE, ELEVADO = "NORMAL", "LEVE", "ELEVADO"

# Motivos de descarte gravados em AVALIACAO.motivo_descarte
SEM_LINHA_DE_BASE = "SEM_LINHA_DE_BASE"
POUCAS_AMOSTRAS = "POUCAS_AMOSTRAS"
MOVIMENTO = "MOVIMENTO"


@dataclass
class RegrasConfig:
    """Parâmetros das regras (tabela REGRAS_CONFIG). Valores iniciais do TCC."""

    janela_min: int = 10
    min_amostras: int = 1
    # 80 passos por janela de 10 min (~480/h). Ajustado depois do T01: o Haylou Fun grava
    # passos em blocos de 1 h; o app calcula os passos por janela pela diferença entre lotes.
    max_passos: int = 80
    sigma_min: float = 3.0
    z_leve: float = 1.5
    z_elevado: float = 3.0
    z_saida_leve: float = 1.0
    z_saida_elevado: float = 2.5
    seq_subida: int = 2
    seq_descida: int = 3
    tempo_min_mudanca_min: int = 20
    cooldown_notif_min: int = 30
    # Calibração e atualização automática da linha de base
    min_janelas_calibracao: int = 12
    dias_atualizacao_base: int = 7
    intervalo_atualizacao_base_h: int = 24

    def validar(self) -> list[str]:
        """Devolve a lista de problemas (vazia se a configuração for coerente)."""
        p: list[str] = []
        if self.janela_min <= 0:
            p.append("janela_min deve ser maior que zero")
        if self.min_amostras < 1:
            p.append("min_amostras deve ser pelo menos 1")
        if self.max_passos < 0:
            p.append("max_passos não pode ser negativo")
        if self.sigma_min <= 0:
            p.append("sigma_min deve ser maior que zero")
        if self.seq_subida < 1 or self.seq_descida < 1:
            p.append("seq_subida e seq_descida devem ser pelo menos 1")
        if self.tempo_min_mudanca_min < 0 or self.cooldown_notif_min < 0:
            p.append("tempos não podem ser negativos")
        if not self.z_leve < self.z_elevado:
            p.append("z_leve deve ser menor que z_elevado")
        # Histerese: a saída de um estado precisa de limiar menor que a entrada nele.
        if not self.z_saida_leve < self.z_leve:
            p.append("z_saida_leve deve ser menor que z_leve (histerese)")
        if not self.z_saida_elevado < self.z_elevado:
            p.append("z_saida_elevado deve ser menor que z_elevado (histerese)")
        if self.min_janelas_calibracao < 2:
            p.append("min_janelas_calibracao deve ser pelo menos 2")
        if self.dias_atualizacao_base < 1 or self.intervalo_atualizacao_base_h < 1:
            p.append("dias_atualizacao_base e intervalo_atualizacao_base_h devem ser pelo menos 1")
        return p


@dataclass(frozen=True)
class LinhaDeBase:
    """Média (mu) e desvio-padrão (sigma) da FC em repouso."""

    mu: float
    sigma: float
    id: int | None = None

    def z(self, fc: float, sigma_min: float) -> float:
        return (fc - self.mu) / max(self.sigma, sigma_min)


@dataclass(frozen=True)
class Janela:
    """Janela de análise (JanelaAnalise): agregado das amostras de um intervalo."""

    inicio: datetime
    fim: datetime
    fc_media: float
    passos: int
    qtd_amostras: int


@dataclass(frozen=True)
class ResultadoInferencia:
    estado: str
    z: float | None
    mudou: bool
    descartada: bool
    motivo: str | None = None


class MaquinaDeEstados:
    """Estado (NORMAL/LEVE/ELEVADO), contadores de sequência e instante da última mudança."""

    def __init__(
        self,
        estado: str = NORMAL,
        seq_subida: int = 0,
        seq_descida: int = 0,
        ultima_mudanca: datetime | None = None,
    ) -> None:
        self.estado = estado
        self.seq_subida = seq_subida
        self.seq_descida = seq_descida
        self.ultima_mudanca = ultima_mudanca

    def _tempo_ok(self, instante: datetime, r: RegrasConfig) -> bool:
        if self.ultima_mudanca is None:
            return True
        return instante - self.ultima_mudanca >= timedelta(minutes=r.tempo_min_mudanca_min)

    def processar(self, instante: datetime, z: float, r: RegrasConfig) -> str | None:
        """Processa uma janela válida. Devolve o novo estado se mudou, senão None.

        Sobe um nível por vez; subida exige `seq_subida` janelas seguidas acima do
        limiar e descida exige `seq_descida` janelas seguidas abaixo do limiar de saída.
        """
        novo: str | None = None
        if self.estado == NORMAL:
            self.seq_subida = self.seq_subida + 1 if z >= r.z_leve else 0
            if self.seq_subida >= r.seq_subida and self._tempo_ok(instante, r):
                novo = LEVE
        elif self.estado == LEVE:
            self.seq_subida = self.seq_subida + 1 if z >= r.z_elevado else 0
            self.seq_descida = self.seq_descida + 1 if z < r.z_saida_leve else 0
            if self.seq_subida >= r.seq_subida and self._tempo_ok(instante, r):
                novo = ELEVADO
            elif self.seq_descida >= r.seq_descida and self._tempo_ok(instante, r):
                novo = NORMAL
        else:  # ELEVADO
            self.seq_descida = self.seq_descida + 1 if z < r.z_saida_elevado else 0
            if self.seq_descida >= r.seq_descida and self._tempo_ok(instante, r):
                novo = LEVE
        if novo:
            self.estado = novo
            self.seq_subida = 0
            self.seq_descida = 0
            self.ultima_mudanca = instante
        return novo


class Inferidor(Protocol):
    """Interface de inferência (RNF04): permite trocar regras por aprendizado de máquina."""

    def avaliar(
        self,
        janela: Janela,
        base: LinhaDeBase | None,
        maquina: MaquinaDeEstados,
        regras: RegrasConfig,
    ) -> ResultadoInferencia: ...


class InferidorPorRegras:
    """Implementação atual do Inferidor. (InferidorML fica como trabalho futuro.)"""

    def avaliar(
        self,
        janela: Janela,
        base: LinhaDeBase | None,
        maquina: MaquinaDeEstados,
        regras: RegrasConfig,
    ) -> ResultadoInferencia:
        if base is None:
            return ResultadoInferencia(maquina.estado, None, False, True, SEM_LINHA_DE_BASE)
        z = base.z(janela.fc_media, regras.sigma_min)
        if janela.qtd_amostras < regras.min_amostras:
            return ResultadoInferencia(maquina.estado, z, False, True, POUCAS_AMOSTRAS)
        if janela.passos > regras.max_passos:
            # Esforço físico: janela descartada, estado e contadores mantidos.
            return ResultadoInferencia(maquina.estado, z, False, True, MOVIMENTO)
        novo = maquina.processar(janela.inicio, z, regras)
        return ResultadoInferencia(maquina.estado, z, novo is not None, False)
