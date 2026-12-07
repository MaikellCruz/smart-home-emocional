"""Modelos ORM (seção 9 da especificação).

Etapa 1: USUARIO, AMOSTRA, ESTADO_ATUAL. Etapa 2: LINHA_BASE, AVALIACAO, REGRAS_CONFIG.
Etapa 3: PREFERENCIAS, DISPOSITIVO, EPISODIO, ACAO_EXECUTADA, SNAPSHOT. Etapa 4: AUTORRELATO.
Etapa 7: FEEDBACK_EPISODIO ("Ajudou?") e HORARIO_SILENCIO. Etapa 8: CONFIG_CASA (assistente). Etapa 9: CONTA, SESSAO_APP, CODIGO_RECUPERACAO (login). São tabelas novas (e não colunas
novas) porque o create_all só cria tabelas que ainda não existem.
"""

from datetime import datetime, time

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.persistencia.banco import Base


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100), default="Usuário")
    consentimento_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Amostra(Base):
    __tablename__ = "amostra"
    # A unicidade (usuario_id, momento) torna o envio idempotente:
    # reenviar a mesma amostra não cria uma linha nova.
    __table_args__ = (
        UniqueConstraint("usuario_id", "momento", name="uq_amostra_usuario_momento"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    # Instante da medição no relógio (vem do Health Connect).
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fc_bpm: Mapped[int] = mapped_column(SmallInteger)
    passos: Mapped[int] = mapped_column(Integer)
    # Instante em que o servidor recebeu a amostra (mede o atraso de sincronização, RNF01).
    recebido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EstadoAtual(Base):
    __tablename__ = "estado_atual"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    estado: Mapped[str] = mapped_column(String(10), default="NORMAL")
    ultima_mudanca: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seq_subida: Mapped[int] = mapped_column(Integer, default=0)
    seq_descida: Mapped[int] = mapped_column(Integer, default=0)
    ultima_notificacao: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LinhaBase(Base):
    """Linha de base pessoal. A vigente é a de maior vigente_desde."""

    __tablename__ = "linha_base"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    mu: Mapped[float] = mapped_column(Float)
    sigma: Mapped[float] = mapped_column(Float)
    n_janelas: Mapped[int] = mapped_column(Integer)
    origem: Mapped[str] = mapped_column(String(12))  # CALIBRACAO ou ATUALIZACAO
    vigente_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Avaliacao(Base):
    """Resultado de cada janela de 10 min, inclusive as descartadas (com o motivo)."""

    __tablename__ = "avaliacao"
    # Cada janela é avaliada uma única vez.
    __table_args__ = (
        UniqueConstraint("usuario_id", "janela_inicio", name="uq_avaliacao_usuario_janela"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    linha_base_id: Mapped[int | None] = mapped_column(ForeignKey("linha_base.id"))
    janela_inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    janela_fim: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fc_media: Mapped[float] = mapped_column(Float)
    passos: Mapped[int] = mapped_column(Integer)
    qtd_amostras: Mapped[int] = mapped_column(Integer)
    descartada: Mapped[bool] = mapped_column(Boolean)
    motivo_descarte: Mapped[str | None] = mapped_column(String(20))
    z: Mapped[float | None] = mapped_column(Float)
    estado: Mapped[str] = mapped_column(String(10))
    mudou: Mapped[bool] = mapped_column(Boolean)
    avaliado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RegrasConfigModelo(Base):
    """Parâmetros das regras (RNF03). Os nomes das colunas são os de RegrasConfig."""

    __tablename__ = "regras_config"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    janela_min: Mapped[int] = mapped_column(Integer)
    min_amostras: Mapped[int] = mapped_column(Integer)
    max_passos: Mapped[int] = mapped_column(Integer)
    sigma_min: Mapped[float] = mapped_column(Float)
    z_leve: Mapped[float] = mapped_column(Float)
    z_elevado: Mapped[float] = mapped_column(Float)
    z_saida_leve: Mapped[float] = mapped_column(Float)
    z_saida_elevado: Mapped[float] = mapped_column(Float)
    seq_subida: Mapped[int] = mapped_column(Integer)
    seq_descida: Mapped[int] = mapped_column(Integer)
    tempo_min_mudanca_min: Mapped[int] = mapped_column(Integer)
    cooldown_notif_min: Mapped[int] = mapped_column(Integer)
    min_janelas_calibracao: Mapped[int] = mapped_column(Integer)
    dias_atualizacao_base: Mapped[int] = mapped_column(Integer)
    intervalo_atualizacao_base_h: Mapped[int] = mapped_column(Integer)


class Preferencias(Base):
    __tablename__ = "preferencias"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    tipo_som: Mapped[str] = mapped_column(String(15), default="CELULAR")
    nome_rotina_alexa: Mapped[str | None] = mapped_column(String(100))
    luz_ativa: Mapped[bool] = mapped_column(Boolean, default=True)
    ar_ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    voz_ativa: Mapped[bool] = mapped_column(Boolean, default=True)
    limite_temp_externa: Mapped[float] = mapped_column(Float, default=28.0)
    temp_alvo_ar: Mapped[float] = mapped_column(Float, default=24.0)
    pausado: Mapped[bool] = mapped_column(Boolean, default=False)


class Dispositivo(Base):
    """Aparelho do Home Assistant. O entity_id fica aqui, nunca no código."""

    __tablename__ = "dispositivo"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))  # LUZ, AR, VOZ, ROTINA
    nome: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[str] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class Episodio(Base):
    """Da primeira ação executada até o retorno a NORMAL (ou o "Desfazer" do usuário)."""

    __tablename__ = "episodio"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estado_max: Mapped[str] = mapped_column(String(10))
    restaurado: Mapped[bool] = mapped_column(Boolean, default=False)


class AcaoExecutada(Base):
    """Cada comando enviado a um aparelho (inclusive os de restauração), com tempos e erro."""

    __tablename__ = "acao_executada"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    episodio_id: Mapped[int] = mapped_column(ForeignKey("episodio.id"), index=True)
    dispositivo_id: Mapped[int] = mapped_column(ForeignKey("dispositivo.id"))
    avaliacao_id: Mapped[int | None] = mapped_column(ForeignKey("avaliacao.id"))
    tipo: Mapped[str] = mapped_column(String(10))
    parametros: Mapped[dict] = mapped_column(JSON)
    restauracao: Mapped[bool] = mapped_column(Boolean, default=False)
    solicitada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    concluida_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sucesso: Mapped[bool] = mapped_column(Boolean)
    erro: Mapped[str | None] = mapped_column(String(300))


class Snapshot(Base):
    """Estado de um aparelho antes da primeira ação do episódio, usado na restauração."""

    __tablename__ = "snapshot"

    id: Mapped[int] = mapped_column(primary_key=True)
    episodio_id: Mapped[int] = mapped_column(ForeignKey("episodio.id"), index=True)
    dispositivo_id: Mapped[int] = mapped_column(ForeignKey("dispositivo.id"))
    estado_json: Mapped[dict] = mapped_column(JSON)
    capturado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    restaurado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Autorrelato(Base):
    """"Estou bem" (BEM) ou "Estou estressado" (ESTRESSADO). Também é a referência do T03."""

    __tablename__ = "autorrelato"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class FeedbackEpisodio(Base):
    """Resposta do usuário a "A casa ajudou?" depois que um episódio termina (eficácia percebida)."""

    __tablename__ = "feedback_episodio"

    id: Mapped[int] = mapped_column(primary_key=True)
    episodio_id: Mapped[int] = mapped_column(ForeignKey("episodio.id"), unique=True)
    ajudou: Mapped[bool] = mapped_column(Boolean)
    respondido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HorarioSilencio(Base):
    """Horário de silêncio: sem luz nem fala da Alexa; só a notificação no celular.

    Horários no fuso do computador do servidor. Se inicio > fim, atravessa a meia-noite.
    """

    __tablename__ = "horario_silencio"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=False)
    inicio: Mapped[time] = mapped_column(Time, default=time(23, 0))
    fim: Mapped[time] = mapped_column(Time, default=time(7, 0))


class ConfigCasa(Base):
    """Configuração da casa feita pelo assistente do app (etapa 8).

    Quando existe, vale mais que o .env: endereço e chave do Home Assistant e a escolha
    dos aparelhos. LIMITAÇÃO: a chave fica no banco local sem criptografia própria
    (o banco só aceita conexões do próprio computador).
    """

    __tablename__ = "config_casa"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    ha_url: Mapped[str | None] = mapped_column(String(255))
    ha_token: Mapped[str | None] = mapped_column(String(600))
    aparelhos_pelo_app: Mapped[bool] = mapped_column(Boolean, default=False)
    atualizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Conta(Base):
    """Login do usuário (etapa 9). A senha nunca é guardada: só o hash scrypt com sal."""

    __tablename__ = "conta"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    nome: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(200))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    senha_trocada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Recuperação com o Google: só o identificador fixo da conta Google e o e-mail
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True)
    google_email: Mapped[str | None] = mapped_column(String(254))
    # Limite de tentativas: 5 erradas → bloqueio de 15 min
    falhas: Mapped[int] = mapped_column(SmallInteger, default=0)
    bloqueado_ate: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessaoApp(Base):
    """Uma sessão por aparelho. Guardamos só o SHA-256 do token (o token fica no celular)."""

    __tablename__ = "sessao_app"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    aparelho: Mapped[str] = mapped_column(String(80))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ultimo_uso: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    encerrada: Mapped[bool] = mapped_column(Boolean, default=False)


class CodigoRecuperacao(Base):
    """Código de recuperação de uso único (guardado como hash scrypt)."""

    __tablename__ = "codigo_recuperacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    codigo_hash: Mapped[str] = mapped_column(String(200))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------- etapa 10: identidade na rede e itens que o celular guardou sem servidor ----------

class ConfigServidor(Base):
    """Valores soltos do servidor (chave → valor): identidade fixa, uuid do Home Assistant."""

    __tablename__ = "config_servidor"

    chave: Mapped[str] = mapped_column(String(40), primary_key=True)
    valor: Mapped[str] = mapped_column(String(400))


class ItemCelular(Base):
    """Algo que aconteceu no celular sem servidor: episódio detectado lá, relato, botão tocado.

    `id_local` é gerado no celular: reenviar o mesmo item não duplica.
    """

    __tablename__ = "item_celular"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    id_local: Mapped[str] = mapped_column(String(64), unique=True)
    tipo: Mapped[str] = mapped_column(String(16))
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    dados: Mapped[str] = mapped_column(String(2000), default="{}")
    recebido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
