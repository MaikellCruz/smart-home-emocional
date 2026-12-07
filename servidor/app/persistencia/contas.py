"""Acesso ao banco para conta, sessões e códigos de recuperação (etapa 9)."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.persistencia.modelos import CodigoRecuperacao, Conta, SessaoApp
from app.seguranca import senhas

TENTATIVAS = 5
BLOQUEIO = timedelta(minutes=15)


def existe_conta(sessao: Session) -> bool:
    return sessao.scalar(select(func.count()).select_from(Conta)) > 0


def conta_do_usuario(sessao: Session, usuario_id: int) -> Conta | None:
    return sessao.get(Conta, usuario_id)


def conta_por_email(sessao: Session, email: str) -> Conta | None:
    return sessao.scalars(select(Conta).where(func.lower(Conta.email) == email.strip().lower())).first()


def conta_por_google(sessao: Session, sub: str) -> Conta | None:
    return sessao.scalars(select(Conta).where(Conta.google_sub == sub)).first()


# ---------- sessões ----------

def abrir_sessao(sessao: Session, usuario_id: int, aparelho: str, agora: datetime,
                 dias: int) -> str:
    """Cria a sessão e devolve o token (só nesta hora; o banco guarda o hash)."""
    token = senhas.novo_token()
    sessao.add(SessaoApp(usuario_id=usuario_id, token_hash=senhas.hash_token(token),
                         aparelho=(aparelho or "Aparelho")[:80], criada_em=agora,
                         ultimo_uso=agora, expira_em=agora + timedelta(days=dias),
                         encerrada=False))
    sessao.flush()
    return token


def sessao_valida(sessao: Session, token: str, agora: datetime) -> SessaoApp | None:
    s = sessao.scalars(select(SessaoApp).where(SessaoApp.token_hash == senhas.hash_token(token))).first()
    if s is None or s.encerrada or s.expira_em <= agora:
        return None
    return s


def renovar(s: SessaoApp, agora: datetime, dias: int) -> bool:
    """Prazo deslizante: cada uso empurra a expiração. Grava no máximo a cada 5 min."""
    if agora - s.ultimo_uso < timedelta(minutes=5):
        return False
    s.ultimo_uso, s.expira_em = agora, agora + timedelta(days=dias)
    return True


def encerrar_sessoes(sessao: Session, usuario_id: int, exceto_id: int | None = None) -> int:
    q = update(SessaoApp).where(SessaoApp.usuario_id == usuario_id, SessaoApp.encerrada.is_(False))
    if exceto_id is not None:
        q = q.where(SessaoApp.id != exceto_id)
    return sessao.execute(q.values(encerrada=True)).rowcount or 0


def sessoes_ativas(sessao: Session, usuario_id: int, agora: datetime) -> list[SessaoApp]:
    return list(sessao.scalars(
        select(SessaoApp).where(SessaoApp.usuario_id == usuario_id, SessaoApp.encerrada.is_(False),
                                SessaoApp.expira_em > agora).order_by(SessaoApp.ultimo_uso.desc())))


# ---------- tentativas ----------

def bloqueada(conta: Conta, agora: datetime) -> bool:
    return conta.bloqueado_ate is not None and conta.bloqueado_ate > agora


def registrar_falha(conta: Conta, agora: datetime) -> None:
    conta.falhas = (conta.falhas or 0) + 1
    if conta.falhas >= TENTATIVAS:
        conta.falhas, conta.bloqueado_ate = 0, agora + BLOQUEIO


def registrar_acerto(conta: Conta) -> None:
    conta.falhas, conta.bloqueado_ate = 0, None


# ---------- códigos de recuperação ----------

def novos_codigos(sessao: Session, usuario_id: int, agora: datetime) -> list[str]:
    """Apaga os antigos e cria 8 novos. Devolve os códigos em texto (só desta vez)."""
    sessao.query(CodigoRecuperacao).filter(CodigoRecuperacao.usuario_id == usuario_id).delete()
    codigos = senhas.gerar_codigos()
    for c in codigos:
        sessao.add(CodigoRecuperacao(usuario_id=usuario_id, codigo_hash=senhas.gerar_hash(c),
                                     criado_em=agora))
    sessao.flush()
    return codigos


def usar_codigo(sessao: Session, usuario_id: int, codigo: str, agora: datetime) -> bool:
    alvo = senhas.normalizar_codigo(codigo)
    for c in sessao.scalars(select(CodigoRecuperacao).where(
            CodigoRecuperacao.usuario_id == usuario_id, CodigoRecuperacao.usado_em.is_(None))):
        if senhas.conferir(alvo, c.codigo_hash):
            c.usado_em = agora
            return True
    return False


def codigos_restantes(sessao: Session, usuario_id: int) -> int:
    return sessao.scalar(select(func.count()).select_from(CodigoRecuperacao).where(
        CodigoRecuperacao.usuario_id == usuario_id, CodigoRecuperacao.usado_em.is_(None)))
