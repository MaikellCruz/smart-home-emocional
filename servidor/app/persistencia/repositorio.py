"""Acesso ao banco usado pelas rotas e pelos serviços."""

import json

from dataclasses import asdict, fields
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.acoes.politica import PreferenciasDados, em_silencio
from app.inferencia.regras import NORMAL, RegrasConfig
from app.persistencia.modelos import (
    AcaoExecutada,
    Amostra,
    Autorrelato,
    Avaliacao,
    Dispositivo,
    Episodio,
    EstadoAtual,
    FeedbackEpisodio,
    HorarioSilencio,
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
    contagem["feedbacks"] = sessao.execute(
        delete(FeedbackEpisodio).where(FeedbackEpisodio.episodio_id.in_(eps))).rowcount or 0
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
    from app.persistencia.modelos import ItemCelular  # etapa 10

    contagem["itens_do_celular"] = sessao.execute(
        delete(ItemCelular).where(ItemCelular.usuario_id == usuario_id)).rowcount or 0
    e = sessao.get(EstadoAtual, usuario_id)
    if e is not None:
        e.estado, e.seq_subida, e.seq_descida = NORMAL, 0, 0
        e.ultima_mudanca = e.ultima_notificacao = None
    return contagem


# ---------- horário de silêncio ----------


def obter_silencio(sessao: Session, usuario_id: int) -> HorarioSilencio:
    """Configuração do horário de silêncio (criada desligada, 23h–7h, na primeira leitura)."""
    h = sessao.get(HorarioSilencio, usuario_id)
    if h is None:
        h = HorarioSilencio(usuario_id=usuario_id, ativo=False, inicio=time(23, 0),
                            fim=time(7, 0))
        sessao.add(h)
        sessao.flush()
    return h


def esta_em_silencio(sessao: Session, usuario_id: int, instante: datetime) -> bool:
    """Compara com o relógio local do computador do servidor (o mesmo fuso da casa)."""
    h = sessao.get(HorarioSilencio, usuario_id)
    if h is None or not h.ativo:
        return False
    return em_silencio(instante.astimezone().time(), h.inicio, h.fim)


# ---------- "A casa ajudou?" ----------

HORAS_PARA_RESPONDER = 12


def episodio_para_feedback(sessao: Session, usuario_id: int, instante: datetime) -> Episodio | None:
    """Último episódio encerrado nas últimas 12 h, com algum ajuste feito e ainda sem resposta.

    Enquanto houver episódio em andamento, não pergunta nada.
    """
    if episodio_aberto(sessao, usuario_id) is not None:
        return None
    houve_ajuste = exists().where(
        AcaoExecutada.episodio_id == Episodio.id,
        AcaoExecutada.sucesso.is_(True),
        AcaoExecutada.restauracao.is_(False),
    )
    respondido = exists().where(FeedbackEpisodio.episodio_id == Episodio.id)
    return sessao.scalars(
        select(Episodio)
        .where(
            Episodio.usuario_id == usuario_id,
            Episodio.fim.is_not(None),
            Episodio.fim >= instante - timedelta(hours=HORAS_PARA_RESPONDER),
            houve_ajuste,
            ~respondido,
        )
        .order_by(Episodio.fim.desc())
        .limit(1)
    ).first()


def feedbacks_de(sessao: Session, episodio_ids: list[int]) -> dict[int, bool]:
    if not episodio_ids:
        return {}
    return {
        f.episodio_id: f.ajudou
        for f in sessao.scalars(
            select(FeedbackEpisodio).where(FeedbackEpisodio.episodio_id.in_(episodio_ids)))
    }


def gravar_feedback(sessao: Session, episodio: Episodio, ajudou: bool,
                    instante: datetime) -> FeedbackEpisodio:
    """Grava ou troca a resposta (a pessoa pode mudar de ideia)."""
    f = sessao.scalars(
        select(FeedbackEpisodio).where(FeedbackEpisodio.episodio_id == episodio.id)).first()
    if f is None:
        f = FeedbackEpisodio(episodio_id=episodio.id, ajudou=ajudou, respondido_em=instante)
        sessao.add(f)
    else:
        f.ajudou, f.respondido_em = ajudou, instante
    sessao.flush()
    return f


# ---------- exportação (LGPD, art. 18: portabilidade) ----------


def exportar_dados(sessao: Session, usuario_id: int) -> dict:
    """Tudo o que o servidor guarda sobre o usuário, em estruturas simples (viram JSON).

    Não inclui os identificadores dos aparelhos no Home Assistant (entity_id), que são
    configuração da casa, e não dados da pessoa.
    """
    u = sessao.get(Usuario, usuario_id)
    p = sessao.get(Preferencias, usuario_id)
    h = sessao.get(HorarioSilencio, usuario_id)
    eps = list(sessao.scalars(
        select(Episodio).where(Episodio.usuario_id == usuario_id).order_by(Episodio.inicio)))
    fb = feedbacks_de(sessao, [e.id for e in eps])

    def acao(a: AcaoExecutada) -> dict:
        return {"tipo": a.tipo, "restauracao": a.restauracao, "parametros": a.parametros,
                "solicitada_em": a.solicitada_em, "concluida_em": a.concluida_em,
                "sucesso": a.sucesso, "erro": a.erro}

    from app.persistencia.modelos import Conta, SessaoApp  # etapa 9

    c = sessao.get(Conta, usuario_id)
    return {
        "usuario": {"consentimento_em": u.consentimento_em, "criado_em": u.criado_em},
        # Senha, códigos e tokens nunca saem do servidor (nem como hash).
        "conta": ({"nome": c.nome, "email": c.email, "criada_em": c.criada_em,
                   "senha_trocada_em": c.senha_trocada_em, "google_email": c.google_email}
                  if c else None),
        "sessoes": [
            {"aparelho": s.aparelho, "criada_em": s.criada_em, "ultimo_uso": s.ultimo_uso,
             "encerrada": s.encerrada}
            for s in sessao.scalars(select(SessaoApp).where(SessaoApp.usuario_id == usuario_id)
                                    .order_by(SessaoApp.criada_em))],
        "preferencias": ({c: getattr(p, c) for c in (
            "tipo_som", "nome_rotina_alexa", "luz_ativa", "ar_ativo", "voz_ativa",
            "limite_temp_externa", "temp_alvo_ar", "pausado")} if p else None),
        "horario_silencio": ({"ativo": h.ativo, "inicio": h.inicio.strftime("%H:%M"),
                              "fim": h.fim.strftime("%H:%M")} if h else None),
        "regras": asdict(obter_regras(sessao, usuario_id)),
        "linhas_de_base": [
            {"mu": b.mu, "sigma": b.sigma, "n_janelas": b.n_janelas, "origem": b.origem,
             "vigente_desde": b.vigente_desde}
            for b in sessao.scalars(select(LinhaBase).where(LinhaBase.usuario_id == usuario_id)
                                    .order_by(LinhaBase.vigente_desde))],
        "amostras": [
            {"momento": a.momento, "fc_bpm": a.fc_bpm, "passos": a.passos,
             "recebido_em": a.recebido_em}
            for a in sessao.scalars(select(Amostra).where(Amostra.usuario_id == usuario_id)
                                    .order_by(Amostra.momento))],
        "avaliacoes": [
            {"janela_inicio": a.janela_inicio, "janela_fim": a.janela_fim,
             "fc_media": a.fc_media, "passos": a.passos, "qtd_amostras": a.qtd_amostras,
             "descartada": a.descartada, "motivo_descarte": a.motivo_descarte, "z": a.z,
             "estado": a.estado, "mudou": a.mudou}
            for a in sessao.scalars(select(Avaliacao).where(Avaliacao.usuario_id == usuario_id)
                                    .order_by(Avaliacao.janela_inicio))],
        "episodios": [
            {"inicio": e.inicio, "fim": e.fim, "estado_max": e.estado_max,
             "restaurado": e.restaurado, "ajudou": fb.get(e.id),
             "acoes": [acao(a) for a in acoes_do_episodio(sessao, e.id)]}
            for e in eps],
        "autorrelatos": [
            {"tipo": r.tipo, "momento": r.momento}
            for r in sessao.scalars(select(Autorrelato).where(Autorrelato.usuario_id == usuario_id)
                                    .order_by(Autorrelato.momento))],
        "do_celular": [
            {"tipo": i.tipo, "momento": i.momento, "dados": json.loads(i.dados or "{}"),
             "recebido_em": i.recebido_em}
            for i in itens_do_celular_entre(sessao, usuario_id, None, None)],
    }


# ---------- etapa 10: itens guardados no celular sem servidor ----------


def gravar_itens_do_celular(
    sessao: Session, usuario_id: int, itens: list[tuple[str, str, datetime, dict]],
    recebido_em: datetime,
) -> tuple[int, int]:
    """itens: (id_local, tipo, momento, dados). Devolve (gravados, repetidos). Não faz commit.

    Relatos ("Estou bem"/"Estou estressado") também entram na tabela de autorrelatos, com o
    horário em que foram feitos (sem acionar a casa: já passou).
    """
    from app.persistencia.modelos import ItemCelular

    ids = [i[0] for i in itens]
    ja = set(sessao.scalars(select(ItemCelular.id_local).where(ItemCelular.id_local.in_(ids))))
    gravados = 0
    vistos: set[str] = set()
    for id_local, tipo, momento, dados in itens:
        if id_local in ja or id_local in vistos:
            continue
        vistos.add(id_local)
        sessao.add(ItemCelular(usuario_id=usuario_id, id_local=id_local, tipo=tipo,
                               momento=momento, dados=json.dumps(dados, ensure_ascii=False),
                               recebido_em=recebido_em))
        if tipo == "AUTORRELATO" and dados.get("tipo") in ("BEM", "ESTRESSADO"):
            sessao.add(Autorrelato(usuario_id=usuario_id, tipo=dados["tipo"], momento=momento))
        gravados += 1
    sessao.flush()
    return gravados, len(itens) - gravados


def itens_do_celular_entre(sessao: Session, usuario_id: int, inicio: datetime | None,
                           fim: datetime | None) -> list:
    from app.persistencia.modelos import ItemCelular

    q = select(ItemCelular).where(ItemCelular.usuario_id == usuario_id)
    if inicio is not None:
        q = q.where(ItemCelular.momento >= inicio)
    if fim is not None:
        q = q.where(ItemCelular.momento <= fim)
    return list(sessao.scalars(q.order_by(ItemCelular.momento)))
