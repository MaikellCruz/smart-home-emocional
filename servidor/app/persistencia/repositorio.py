"""Acesso ao banco usado pelas rotas."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.persistencia.modelos import Amostra, EstadoAtual, Usuario


def garantir_usuario_padrao(sessao: Session) -> Usuario:
    """O protótipo tem um único usuário; cria-o (e o estado inicial) se ainda não existir."""
    usuario = sessao.scalars(select(Usuario).order_by(Usuario.id).limit(1)).first()
    if usuario is None:
        usuario = Usuario()
        sessao.add(usuario)
        sessao.flush()
    if sessao.get(EstadoAtual, usuario.id) is None:
        sessao.add(EstadoAtual(usuario_id=usuario.id, estado="NORMAL"))
    sessao.commit()
    return usuario


def obter_usuario(sessao: Session) -> Usuario | None:
    return sessao.scalars(select(Usuario).order_by(Usuario.id).limit(1)).first()


def gravar_amostras(
    sessao: Session,
    usuario_id: int,
    amostras: list[tuple[datetime, int, int]],
    recebido_em: datetime,
) -> tuple[int, int]:
    """Grava as amostras (momento, fc_bpm, passos) sem duplicar.

    Devolve (recebidas, duplicadas). Uma amostra é duplicada quando já existe outra
    do mesmo usuário no mesmo instante, no banco ou no próprio lote.
    """
    total = len(amostras)
    if total == 0:
        return 0, 0

    # Remove repetições dentro do próprio lote (o mesmo instante em fusos diferentes
    # é o mesmo momento; por isso a chave é convertida para UTC).
    unicas: dict[datetime, tuple[datetime, int, int]] = {}
    for momento, fc, passos in amostras:
        unicas.setdefault(momento.astimezone(timezone.utc), (momento, fc, passos))

    linhas = [
        {
            "usuario_id": usuario_id,
            "momento": momento,
            "fc_bpm": fc,
            "passos": passos,
            "recebido_em": recebido_em,
        }
        for momento, fc, passos in unicas.values()
    ]
    comando = (
        pg_insert(Amostra)
        .values(linhas)
        .on_conflict_do_nothing(constraint="uq_amostra_usuario_momento")
        .returning(Amostra.id)
    )
    recebidas = len(sessao.execute(comando).all())
    return recebidas, total - recebidas
