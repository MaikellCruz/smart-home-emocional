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


# ---------- etapa 4 ----------

class AutorrelatoEntrada(BaseModel):
    tipo: Literal["BEM", "ESTRESSADO"]
    momento: AwareDatetime


class RespostaAutorrelato(BaseModel):
    estado: Estado
    acoes_suspensas_ate: datetime | None
    acoes: list[AcaoResultado] = []


class PreferenciasEsquema(BaseModel):
    tipo_som: Literal["ROTINA_ALEXA", "CELULAR", "NENHUM"]
    nome_rotina_alexa: str | None = Field(default=None, max_length=100)
    luz_ativa: bool
    ar_ativo: bool
    voz_ativa: bool
    limite_temp_externa: float = Field(ge=15, le=45)
    temp_alvo_ar: float = Field(ge=18, le=30)  # faixa aceita pelo ar LG do projeto
    pausado: bool


class RegrasEsquema(BaseModel):
    janela_min: int = Field(ge=1, le=60)
    min_amostras: int = Field(ge=1, le=60)
    max_passos: int = Field(ge=0)
    sigma_min: float = Field(gt=0)
    z_leve: float
    z_elevado: float
    z_saida_leve: float
    z_saida_elevado: float
    seq_subida: int = Field(ge=1)
    seq_descida: int = Field(ge=1)
    tempo_min_mudanca_min: int = Field(ge=0)
    cooldown_notif_min: int = Field(ge=0)
    min_janelas_calibracao: int = Field(ge=2)
    dias_atualizacao_base: int = Field(ge=1)
    intervalo_atualizacao_base_h: int = Field(ge=1)


class DispositivoSaida(BaseModel):
    id: int
    tipo: str
    nome: str
    ativo: bool


class UltimaAmostra(BaseModel):
    momento: datetime
    fc_bpm: int
    passos: int
    recebido_em: datetime


class RespostaEstado(BaseModel):
    """GET /v1/estado: tudo o que o painel do app precisa, sem enviar amostras."""

    estado: Estado
    ultima_mudanca: datetime | None
    ultima_amostra: UltimaAmostra | None
    calibrado: bool
    pausado: bool
    acoes_suspensas_ate: datetime | None
    episodio_em_andamento: bool
    consentimento: bool
    modo_demonstracao: bool


class AvaliacaoSaida(BaseModel):
    janela_inicio: datetime
    janela_fim: datetime
    fc_media: float
    passos: int
    qtd_amostras: int
    descartada: bool
    motivo_descarte: str | None
    z: float | None
    estado: Estado
    mudou: bool


class AcaoHistorico(BaseModel):
    tipo: str
    restauracao: bool
    sucesso: bool
    erro: str | None
    solicitada_em: datetime
    concluida_em: datetime
    duracao_s: float


class EpisodioSaida(BaseModel):
    id: int
    inicio: datetime
    fim: datetime | None
    estado_max: Estado
    restaurado: bool
    acoes: list[AcaoHistorico]


class AutorrelatoSaida(BaseModel):
    tipo: Literal["BEM", "ESTRESSADO"]
    momento: datetime


class RespostaHistorico(BaseModel):
    inicio: datetime
    fim: datetime
    avaliacoes: list[AvaliacaoSaida]
    episodios: list[EpisodioSaida]
    autorrelatos: list[AutorrelatoSaida]


class RespostaRestauracao(BaseModel):
    restaurado: bool
    resultados: list[AcaoResultado]


class RespostaExclusao(BaseModel):
    excluido: bool
    contagem: dict[str, int]


class DemoEstadoEntrada(BaseModel):
    estado: Estado
