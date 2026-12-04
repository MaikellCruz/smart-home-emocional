"""Modelos ORM (seção 9 da especificação).

Etapa 1: USUARIO, AMOSTRA, ESTADO_ATUAL. Etapa 2: LINHA_BASE, AVALIACAO, REGRAS_CONFIG.
Etapa 3: PREFERENCIAS, DISPOSITIVO, EPISODIO, ACAO_EXECUTADA, SNAPSHOT. Etapa 4: AUTORRELATO.
"""

from datetime import datetime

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
