"""Acesso ao banco usado pelas rotas e pelos serviços."""

from dataclasses import asdict, fields
from datetime import datetime, timezone

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.inferencia.regras import NORMAL, RegrasConfig
from app.persistencia.modelos import (
    Amostra,
    Avaliacao,
    EstadoAtual,
    LinhaBase,
    RegrasConfigModelo,
    Usuario,
)

# ---------- usuário, estado e regras ----------


def garantir_usuario_padrao(sessao: Session) -> Usuario:
    """O protótipo tem um único usuário; cria-o, o estado inicial e as regras padrão."""
    usuario = sessao.scalars(select(Usuario).order_by(Usuario.id).limit(1)).first()
    if usuario is None:
        usuario = Usuario()
        sessao.add(usuario)
        sessao.flush()
    if sessao.get(EstadoAtual, usuario.id) is None:
        sessao.add(EstadoAtual(usuario_id=usuario.id, estado=NORMAL, seq_subida=0, seq_descida=0))
    if sessao.get(RegrasConfigModelo, usuario.id) is None:
        sessao.add(RegrasConfigModelo(usuario_id=usuario.id, **asdict(RegrasConfig())))
    sessao.commit()
    return usuario


def obter_usuario(sessao: Session) -> Usuario | None:
    return sessao.scalars(select(Usuario).order_by(Usuario.id).limit(1)).first()


def obter_regras(sessao: Session, usuario_id: int) -> RegrasConfig:
    modelo = sessao.get(RegrasConfigModelo, usuario_id)
    if modelo is None:
        return RegrasConfig()
    return RegrasConfig(**{f.name: getattr(modelo, f.name) for f in fields(RegrasConfig)})


# ---------- amostras ----------


def gravar_amostras(
    sessao: Session,
    usuario_id: int,
    amostras: list[tuple[datetime, int, int]],
    recebido_em: datetime,
) -> tuple[list[datetime], int]:
    """Grava as amostras (momento, fc_bpm, passos) sem duplicar.

    Devolve (momentos gravados agora, quantidade de duplicadas). Uma amostra é
    duplicada quando já existe outra do mesmo usuário no mesmo instante, no banco
    ou no próprio lote.
    """
    total = len(amostras)
    if total == 0:
        return [], 0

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
        .returning(Amostra.momento)
    )
    gravados = list(sessao.scalars(comando).all())
    return gravados, total - len(gravados)


def amostras_entre(
    sessao: Session, usuario_id: int, inicio: datetime, fim: datetime
) -> list[tuple[datetime, int, int]]:
    """Amostras com inicio <= momento < fim, em ordem de tempo."""
    linhas = sessao.execute(
        select(Amostra.momento, Amostra.fc_bpm, Amostra.passos)
        .where(Amostra.usuario_id == usuario_id, Amostra.momento >= inicio, Amostra.momento < fim)
        .order_by(Amostra.momento)
    ).all()
    return [(m, fc, p) for m, fc, p in linhas]


def existe_amostra_desde(sessao: Session, usuario_id: int, instante: datetime) -> bool:
    return bool(
        sessao.scalar(
            select(
                exists().where(Amostra.usuario_id == usuario_id, Amostra.momento >= instante)
            )
        )
    )


# ---------- avaliações e linha de base ----------


def ultima_janela_avaliada(sessao: Session, usuario_id: int) -> datetime | None:
    return sessao.scalar(
        select(func.max(Avaliacao.janela_inicio)).where(Avaliacao.usuario_id == usuario_id)
    )


def linha_base_vigente(sessao: Session, usuario_id: int) -> LinhaBase | None:
    return sessao.scalars(
        select(LinhaBase)
        .where(LinhaBase.usuario_id == usuario_id)
        .order_by(LinhaBase.vigente_desde.desc(), LinhaBase.id.desc())
        .limit(1)
    ).first()


def fc_de_janelas_em_repouso(sessao: Session, usuario_id: int, desde: datetime) -> list[float]:
    """FC média das janelas válidas, em estado NORMAL e sem passos, desde `desde`.

    São as únicas usadas para atualizar a linha de base (o estresse não entra no padrão).
    """
    return list(
        sessao.scalars(
            select(Avaliacao.fc_media).where(
                Avaliacao.usuario_id == usuario_id,
                Avaliacao.janela_inicio >= desde,
                Avaliacao.descartada.is_(False),
                Avaliacao.estado == NORMAL,
                Avaliacao.passos == 0,
            )
        ).all()
    )
