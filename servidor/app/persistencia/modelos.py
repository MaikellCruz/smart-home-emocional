"""Modelos ORM da etapa 1: USUARIO, AMOSTRA e ESTADO_ATUAL (seção 9 da especificação).

As demais tabelas (LINHA_BASE, AVALIACAO, PREFERENCIAS, ...) entram nas próximas etapas.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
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
