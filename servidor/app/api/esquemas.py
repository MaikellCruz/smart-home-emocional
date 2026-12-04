"""Formatos JSON da API (seção 8 da especificação). Campos em snake_case."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

MAX_AMOSTRAS_POR_LOTE = 500


# ---------- POST /v1/amostras ----------

class AmostraEntrada(BaseModel):
    # AwareDatetime exige fuso horário (ex.: 2026-10-22T14:02:00-03:00).
    momento: AwareDatetime
    fc_bpm: int = Field(ge=30, le=220)
    passos: int = Field(ge=0)


class LoteAmostras(BaseModel):
    lote_id: UUID
    enviado_em: AwareDatetime
    # Lista vazia é aceita: serve para o app consultar o estado sem dados novos.
    amostras: list[AmostraEntrada] = Field(max_length=MAX_AMOSTRAS_POR_LOTE)


class AcaoResultado(BaseModel):
    tipo: Literal["LUZ", "AR", "VOZ", "ROTINA"]
    status: Literal["SUCESSO", "FALHA", "IGNORADA"]
    motivo: str | None = None
    erro: str | None = None


class BotaoNotificacao(BaseModel):
    id: Literal["TOCAR_AUDIO", "ESTOU_BEM"]
    rotulo: str


class Notificacao(BaseModel):
    deve_notificar: bool
    titulo: str | None = None
    mensagem: str | None = None
    botoes: list[BotaoNotificacao] = []


Estado = Literal["NORMAL", "LEVE", "ELEVADO"]


class RespostaAmostras(BaseModel):
    lote_id: UUID
    recebidas: int
    duplicadas: int
    avaliado_em: datetime
    estado: Estado
    estado_anterior: Estado
    mudou: bool
    z: float | None = None
    acoes: list[AcaoResultado] = []
    notificacao: Notificacao


# ---------- POST /v1/consentimento ----------

class ConsentimentoEntrada(BaseModel):
    aceito: bool


class RespostaConsentimento(BaseModel):
    aceito: bool
    consentimento_em: datetime | None


# ---------- GET /v1/saude ----------

class RespostaSaude(BaseModel):
    status: Literal["ok"]
    banco: Literal["ok", "falha"]


# ---------- POST e GET /v1/calibracao ----------

class CalibracaoEntrada(BaseModel):
    """Período de repouso usado para calcular a linha de base (inicio <= momento < fim)."""

    inicio: AwareDatetime
    fim: AwareDatetime


class RespostaCalibracao(BaseModel):
    mu: float
    sigma: float
    n_janelas: int
    origem: Literal["CALIBRACAO", "ATUALIZACAO"]
    vigente_desde: datetime


class RespostaLinhaBaseAtual(BaseModel):
    """GET /v1/calibracao: linha de base vigente (calibrado=false se ainda não houver)."""

    calibrado: bool
    mu: float | None = None
    sigma: float | None = None
    n_janelas: int | None = None
    origem: Literal["CALIBRACAO", "ATUALIZACAO"] | None = None
    vigente_desde: datetime | None = None
