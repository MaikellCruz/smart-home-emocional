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
    id: Literal["TOCAR_AUDIO", "RESPIRAR", "ESTOU_BEM"]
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
    # Para a tela inicial do app, sem expor dados técnicos:
    ajustes_ativos: list[str] = []  # tipos de ação (LUZ, AR, VOZ) aplicados no episódio aberto
    padrao_bpm: float | None = None  # média (mu) da linha de base vigente
    feedback_pendente: "EpisodioPendente | None" = None  # pergunta "A casa ajudou?"
    em_silencio: bool = False  # dentro do horário de silêncio agora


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
    ajudou: bool | None = None  # resposta a "A casa ajudou?" (None = sem resposta)


class AutorrelatoSaida(BaseModel):
    tipo: Literal["BEM", "ESTRESSADO"]
    momento: datetime


class RespostaHistorico(BaseModel):
    inicio: datetime
    fim: datetime
    avaliacoes: list[AvaliacaoSaida]
    episodios: list[EpisodioSaida]
    autorrelatos: list[AutorrelatoSaida]
    # etapa 10: o que o celular registrou sozinho enquanto estava sem servidor
    do_celular: list[dict] = Field(default_factory=list)


class RespostaRestauracao(BaseModel):
    restaurado: bool
    resultados: list[AcaoResultado]


class RespostaExclusao(BaseModel):
    excluido: bool
    contagem: dict[str, int]


class DemoEstadoEntrada(BaseModel):
    estado: Estado


# ---------- etapa 7: "A casa ajudou?", horário de silêncio e exportação ----------

class EpisodioPendente(BaseModel):
    """Episódio encerrado que ainda espera a resposta "A casa ajudou?"."""

    id: int
    inicio: datetime
    fim: datetime
    estado_max: Estado


class FeedbackEntrada(BaseModel):
    ajudou: bool


class FeedbackSaida(BaseModel):
    episodio_id: int
    ajudou: bool
    respondido_em: datetime


HORA_HHMM = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class SilencioEsquema(BaseModel):
    """Horário de silêncio. Se inicio > fim, a faixa atravessa a meia-noite (ex.: 23:00–07:00)."""

    ativo: bool
    inicio: str = Field(pattern=HORA_HHMM, examples=["23:00"])
    fim: str = Field(pattern=HORA_HHMM, examples=["07:00"])


RespostaEstado.model_rebuild()


# ---------- etapa 8: assistente de primeira configuração ----------

class CasaHAEntrada(BaseModel):
    url: str = Field(min_length=8, max_length=255, examples=["http://192.168.3.98"])
    token: str = Field(min_length=20, max_length=600)


class CasaHASaida(BaseModel):
    configurado: bool
    url: str | None = None
    origem: Literal["app", "env"] | None = None  # de onde veio a configuração em uso
    aparelhos_encontrados: int | None = None  # só na resposta do PUT


TipoAparelho = Literal["LUZ", "AR", "VOZ"]


class AparelhoHA(BaseModel):
    entity_id: str
    nome: str
    tipo: TipoAparelho
    disponivel: bool


class RespostaAparelhos(BaseModel):
    aparelhos: list[AparelhoHA]
    escolhidos: dict[str, str | None]  # LUZ/AR/VOZ → entity_id em uso (None = nenhum)


class EscolhaAparelhos(BaseModel):
    LUZ: str | None = None
    AR: str | None = None
    VOZ: str | None = None


class TesteAparelhoEntrada(BaseModel):
    tipo: TipoAparelho
    entity_id: str = Field(min_length=3, max_length=255)


class TesteAparelhoSaida(BaseModel):
    ok: bool
    mensagem: str


# ---------- etapa 9: conta, login e recuperação ----------

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class EstadoConta(BaseModel):
    existe: bool
    google_disponivel: bool
    google_client_id: str | None = None  # público: o app precisa dele para pedir o token


class CriarContaEntrada(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    email: str = Field(pattern=EMAIL, max_length=254)
    senha: str = Field(max_length=200)
    aparelho: str = Field(default="Aparelho", max_length=80)


class EntrarEntrada(BaseModel):
    email: str = Field(max_length=254)
    senha: str = Field(max_length=200)
    aparelho: str = Field(default="Aparelho", max_length=80)


class RecuperarCodigoEntrada(BaseModel):
    email: str = Field(max_length=254)
    codigo: str = Field(max_length=20)
    nova_senha: str = Field(max_length=200)
    aparelho: str = Field(default="Aparelho", max_length=80)


class RecuperarGoogleEntrada(BaseModel):
    id_token: str = Field(min_length=20, max_length=4096)
    nova_senha: str = Field(max_length=200)
    aparelho: str = Field(default="Aparelho", max_length=80)


class RespostaLogin(BaseModel):
    token: str  # token de sessão: o app guarda e envia no Authorization
    nome: str
    email: str
    codigos: list[str] | None = None  # só ao criar a conta ou gerar novos
    codigos_restantes: int | None = None


class SessaoSaida(BaseModel):
    id: int
    aparelho: str
    criada_em: datetime
    ultimo_uso: datetime
    atual: bool


class ContaSaida(BaseModel):
    nome: str
    email: str
    google_email: str | None
    codigos_restantes: int
    sessoes: list[SessaoSaida]


class TrocarSenhaEntrada(BaseModel):
    senha_atual: str = Field(max_length=200)
    nova_senha: str = Field(max_length=200)


class ConfirmarSenhaEntrada(BaseModel):
    senha: str = Field(max_length=200)


class VincularGoogleEntrada(BaseModel):
    id_token: str = Field(min_length=20, max_length=4096)


class CodigosSaida(BaseModel):
    codigos: list[str]


# ---------- etapa 10: conexão fácil, troca de rede e modo offline ----------

class ServidorInfo(BaseModel):
    """GET /v1/servidor (sem token): quem é este servidor (o app confere a identidade)."""

    servidor_id: str
    nome: str
    tem_conta: bool
    versao: str = "1"


class ParearEntrada(BaseModel):
    codigo: str = Field(min_length=6, max_length=12, examples=["482913"])
    aparelho: str | None = Field(default=None, max_length=80)


class ParearSaida(BaseModel):
    servidor_id: str
    nome: str
    tem_conta: bool
    # Código de acesso da instalação: só enquanto não existe conta (depois, o app entra com
    # e-mail e senha e este campo vem vazio).
    token: str | None = None


class CodigoAtual(BaseModel):
    codigo: str
    expira_em: datetime
    segundos: int
    parado: bool = False


class HAEncontradoSaida(BaseModel):
    nome: str
    url: str
    versao: str
    uuid: str
    em_uso: bool = False


class RespostaProcurarHA(BaseModel):
    encontrados: list[HAEncontradoSaida]


class EntrarHAEntrada(BaseModel):
    url: str = Field(min_length=8, max_length=300)


class EntrarHASaida(BaseModel):
    endereco: str  # página de login do Home Assistant (abrir no navegador)


class ReencontrarHASaida(BaseModel):
    ok: bool
    url: str | None = None
    mensagem: str


class AparelhoSituacao(BaseModel):
    tipo: str
    nome: str
    ok: bool
    detalhe: str | None = None


class SituacaoCasa(BaseModel):
    servidor_nome: str
    servidor_ip: str
    ha_configurado: bool
    ha_ok: bool
    ha_url: str | None = None
    ha_reencontrado: bool = False
    aparelhos: list[AparelhoSituacao]


class PacoteOffline(BaseModel):
    """Tudo o que o celular precisa para avaliar sozinho, sem servidor."""

    regras: dict
    calibrado: bool
    mu: float | None = None
    sigma: float | None = None
    linha_base_desde: datetime | None = None
    estado: Estado
    seq_subida: int
    seq_descida: int
    ultima_mudanca: datetime | None = None
    ultima_notificacao: datetime | None = None
    ultima_janela: datetime | None = None
    tipo_som: str
    silencio_ativo: bool
    silencio_inicio: str
    silencio_fim: str
    gerado_em: datetime


class ItemCelularEntrada(BaseModel):
    id_local: str = Field(min_length=8, max_length=64)
    tipo: Literal["EPISODIO", "AUTORRELATO", "ACAO"]
    momento: AwareDatetime
    dados: dict = Field(default_factory=dict)


class LoteItensCelular(BaseModel):
    itens: list[ItemCelularEntrada] = Field(max_length=500)


class RespostaItensCelular(BaseModel):
    gravados: int
    repetidos: int


class ItemCelularSaida(BaseModel):
    tipo: str
    momento: datetime
    dados: dict
