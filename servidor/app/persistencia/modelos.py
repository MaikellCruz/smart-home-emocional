"""Modelos ORM (seção 9 da especificação).

Etapa 1: USUARIO, AMOSTRA, ESTADO_ATUAL. Etapa 2: LINHA_BASE, AVALIACAO, REGRAS_CONFIG.
As demais tabelas (PREFERENCIAS, DISPOSITIVO, EPISODIO, ...) entram nas próximas etapas.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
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
