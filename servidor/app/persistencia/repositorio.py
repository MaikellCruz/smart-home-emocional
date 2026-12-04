"""Acesso ao banco usado pelas rotas e pelos serviços."""

from dataclasses import asdict, fields
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.acoes.politica import PreferenciasDados
from app.inferencia.regras import NORMAL, RegrasConfig
from app.persistencia.modelos import (
    AcaoExecutada,
    Amostra,
    Autorrelato,
    Avaliacao,
    Dispositivo,
    Episodio,
    EstadoAtual,
    LinhaBase,
    Preferencias,
    RegrasConfigModelo,
    Snapshot,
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
    if sessao.get(Preferencias, usuario.id) is None:
        sessao.add(Preferencias(usuario_id=usuario.id, **asdict(PreferenciasDados())))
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


# ---------- preferências e dispositivos (etapa 3) ----------


def obter_preferencias(sessao: Session, usuario_id: int) -> PreferenciasDados:
    p = sessao.get(Preferencias, usuario_id)
    if p is None:
        return PreferenciasDados()
    return PreferenciasDados(**{f.name: getattr(p, f.name) for f in fields(PreferenciasDados)})


NOMES_PADRAO = {"LUZ": "Luminária", "AR": "Ar-condicionado", "VOZ": "Echo Dot"}


def sincronizar_dispositivos(
    sessao: Session, usuario_id: int, entidades: dict[str, str | None]
) -> None:
    """Grava em DISPOSITIVO os entity_id informados no .env (tipo → entity_id).

    Tipo sem entity_id fica inativo. Assim o entity_id nunca fica no código.
    """
    for tipo, entity_id in entidades.items():
        d = sessao.scalars(
            select(Dispositivo).where(Dispositivo.usuario_id == usuario_id, Dispositivo.tipo == tipo)
        ).first()
        if entity_id:
            if d is None:
                sessao.add(Dispositivo(usuario_id=usuario_id, tipo=tipo,
                                       nome=NOMES_PADRAO.get(tipo, tipo),
                                       entity_id=entity_id, ativo=True))
            else:
                d.entity_id, d.ativo = entity_id, True
        elif d is not None:
            d.ativo = False
    sessao.commit()


def dispositivos_ativos(sessao: Session, usuario_id: int) -> dict[str, Dispositivo]:
    ds = sessao.scalars(
        select(Dispositivo).where(Dispositivo.usuario_id == usuario_id, Dispositivo.ativo.is_(True))
    ).all()
    return {d.tipo: d for d in ds}


# ---------- episódios, ações e snapshots ----------


def episodio_aberto(sessao: Session, usuario_id: int) -> Episodio | None:
    return sessao.scalars(
        select(Episodio)
        .where(Episodio.usuario_id == usuario_id, Episodio.fim.is_(None))
        .order_by(Episodio.id.desc())
        .limit(1)
    ).first()


def tipos_executados_com_sucesso(sessao: Session, episodio_id: int) -> set[str]:
    return set(
        sessao.scalars(
            select(AcaoExecutada.tipo).where(
                AcaoExecutada.episodio_id == episodio_id,
                AcaoExecutada.sucesso.is_(True),
                AcaoExecutada.restauracao.is_(False),
            )
        ).all()
    )


def dispositivos_com_snapshot(sessao: Session, episodio_id: int) -> set[int]:
    return set(
        sessao.scalars(select(Snapshot.dispositivo_id).where(Snapshot.episodio_id == episodio_id))
    )


def snapshots_a_restaurar(sessao: Session, episodio_id: int) -> list[Snapshot]:
    return list(
        sessao.scalars(
            select(Snapshot)
            .where(Snapshot.episodio_id == episodio_id, Snapshot.restaurado_em.is_(None))
            .order_by(Snapshot.id)
        )
    )


def ultimos_parametros_ok(sessao: Session, episodio_id: int, dispositivo_id: int) -> dict | None:
    """Parâmetros do último comando bem-sucedido no aparelho (para detectar alteração manual)."""
    return sessao.scalars(
        select(AcaoExecutada.parametros)
        .where(
            AcaoExecutada.episodio_id == episodio_id,
            AcaoExecutada.dispositivo_id == dispositivo_id,
            AcaoExecutada.sucesso.is_(True),
            AcaoExecutada.restauracao.is_(False),
        )
        .order_by(AcaoExecutada.id.desc())
        .limit(1)
    ).first()


# ---------- etapa 4: autorrelato, histórico, exclusão e retenção ----------

SUSPENSAO_APOS_BEM_MIN = 30  # "Estou bem" suspende ações e avisos por 30 min (seção 6.3)


def acoes_suspensas_ate(sessao: Session, usuario_id: int) -> datetime | None:
    """Fim da suspensão se o último autorrelato for BEM e ainda estiver valendo."""
    ultimo = sessao.scalars(
        select(Autorrelato)
        .where(Autorrelato.usuario_id == usuario_id)
        .order_by(Autorrelato.momento.desc(), Autorrelato.id.desc())
        .limit(1)
    ).first()
    if ultimo is None or ultimo.tipo != "BEM":
        return None
    return ultimo.momento + timedelta(minutes=SUSPENSAO_APOS_BEM_MIN)


def ultima_amostra(sessao: Session, usuario_id: int) -> Amostra | None:
    return sessao.scalars(
        select(Amostra)
        .where(Amostra.usuario_id == usuario_id)
        .order_by(Amostra.momento.desc())
        .limit(1)
    ).first()


def avaliacoes_entre(
    sessao: Session, usuario_id: int, inicio: datetime, fim: datetime, limite: int
) -> list[Avaliacao]:
    return list(
        sessao.scalars(
            select(Avaliacao)
            .where(Avaliacao.usuario_id == usuario_id, Avaliacao.janela_inicio >= inicio,
                   Avaliacao.janela_inicio < fim)
            .order_by(Avaliacao.janela_inicio.desc())
            .limit(limite)
        )
    )[::-1]


def episodios_entre(
    sessao: Session, usuario_id: int, inicio: datetime, fim: datetime
) -> list[Episodio]:
    return list(
        sessao.scalars(
            select(Episodio)
            .where(
                Episodio.usuario_id == usuario_id,
                Episodio.inicio < fim,
                (Episodio.fim.is_(None)) | (Episodio.fim >= inicio),
            )
            .order_by(Episodio.inicio)
        )
    )


def acoes_do_episodio(sessao: Session, episodio_id: int) -> list[AcaoExecutada]:
    return list(
        sessao.scalars(
            select(AcaoExecutada)
            .where(AcaoExecutada.episodio_id == episodio_id)
            .order_by(AcaoExecutada.id)
        )
    )


def autorrelatos_entre(
    sessao: Session, usuario_id: int, inicio: datetime, fim: datetime
) -> list[Autorrelato]:
    return list(
        sessao.scalars(
            select(Autorrelato)
            .where(Autorrelato.usuario_id == usuario_id, Autorrelato.momento >= inicio,
                   Autorrelato.momento < fim)
            .order_by(Autorrelato.momento)
        )
    )


def apagar_amostras_antigas(sessao: Session, usuario_id: int, antes_de: datetime) -> int:
    r = sessao.execute(
        delete(Amostra).where(Amostra.usuario_id == usuario_id, Amostra.momento < antes_de)
    )
    return r.rowcount or 0


def excluir_dados(sessao: Session, usuario_id: int) -> dict[str, int]:
    """DELETE /v1/dados (LGPD): apaga os dados de saúde e tudo o que deriva deles.

    Mantém o usuário, o consentimento, as preferências, as regras e os dispositivos.
    """
    eps = select(Episodio.id).where(Episodio.usuario_id == usuario_id)
    contagem = {}
    contagem["acoes"] = sessao.execute(
        delete(AcaoExecutada).where(AcaoExecutada.episodio_id.in_(eps))).rowcount or 0
    sessao.execute(delete(Snapshot).where(Snapshot.episodio_id.in_(eps)))
    contagem["episodios"] = sessao.execute(
        delete(Episodio).where(Episodio.usuario_id == usuario_id)).rowcount or 0
    contagem["avaliacoes"] = sessao.execute(
        delete(Avaliacao).where(Avaliacao.usuario_id == usuario_id)).rowcount or 0
    contagem["linhas_de_base"] = sessao.execute(
        delete(LinhaBase).where(LinhaBase.usuario_id == usuario_id)).rowcount or 0
    contagem["amostras"] = sessao.execute(
        delete(Amostra).where(Amostra.usuario_id == usuario_id)).rowcount or 0
    contagem["autorrelatos"] = sessao.execute(
        delete(Autorrelato).where(Autorrelato.usuario_id == usuario_id)).rowcount or 0
    e = sessao.get(EstadoAtual, usuario_id)
    if e is not None:
        e.estado, e.seq_subida, e.seq_descida = NORMAL, 0, 0
        e.ultima_mudanca = e.ultima_notificacao = None
    return contagem
