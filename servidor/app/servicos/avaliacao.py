"""ServicoAvaliacao: orquestra a avaliação de cada lote (seção 5.3 da especificação).

Etapa 2: monta as janelas, chama o Inferidor, grava AVALIACAO e atualiza ESTADO_ATUAL.
Etapa 3: reage à mudança de estado (política de ações, atuadores, episódio e restauração).
Etapa 4: conteúdo da notificação e suspensão após "Estou bem".

Regras de janela adotadas:
- janelas fixas alinhadas ao relógio (ex.: 14:00–14:10);
- cada janela é avaliada uma única vez, assim que tem `min_amostras` amostras;
- amostra que chega atrasada, de uma janela anterior à última avaliada, é gravada
  mas não muda o estado (a ordem das janelas precisa ser respeitada pela máquina).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import obter_config
from app.inferencia.janelas import inicio_da_janela, montar_janelas
from app.inferencia.regras import (
    Inferidor,
    InferidorPorRegras,
    Janela,
    LinhaDeBase,
    MaquinaDeEstados,
    RegrasConfig,
)
from app.persistencia import repositorio
from app.persistencia.modelos import Avaliacao, EstadoAtual, LinhaBase
from app.atuadores.gerenciador import SUCESSO
from app.servicos.acoes import ResultadoAcao, reagir
from app.servicos.ambiente import Ambiente
from app.servicos.notificacao import NotificacaoDados, montar_notificacao


@dataclass(frozen=True)
class ResultadoLote:
    estado_anterior: str
    estado: str
    mudou: bool
    z: float | None  # escore z da última janela válida avaliada neste lote
    acoes: list[ResultadoAcao] = field(default_factory=list)
    notificacao: NotificacaoDados = field(default_factory=lambda: NotificacaoDados(False))


def atualizar_linha_base_se_necessario(
    sessao: Session, usuario_id: int, regras: RegrasConfig, agora: datetime
) -> LinhaBase | None:
    """Recalcula mu e sigma no máximo a cada `intervalo_atualizacao_base_h` horas.

    Usa só janelas válidas, em NORMAL e sem passos, dos últimos `dias_atualizacao_base`
    dias. Só atualiza depois da primeira calibração e se houver janelas suficientes.
    """
    atual = repositorio.linha_base_vigente(sessao, usuario_id)
    if atual is None:
        return None
    if agora - atual.vigente_desde < timedelta(hours=regras.intervalo_atualizacao_base_h):
        return None
    fcs = repositorio.fc_de_janelas_em_repouso(
        sessao, usuario_id, agora - timedelta(days=regras.dias_atualizacao_base)
    )
    if len(fcs) < regras.min_janelas_calibracao:
        return None
    nova = LinhaBase(
        usuario_id=usuario_id,
        mu=statistics.fmean(fcs),
        sigma=statistics.stdev(fcs),
        n_janelas=len(fcs),
        origem="ATUALIZACAO",
        vigente_desde=agora,
    )
    sessao.add(nova)
    sessao.flush()
    return nova


def _janela_atrasada(avaliacao: Avaliacao | None, agora: datetime, limite_min: int) -> bool:
    """A última janela avaliada terminou há mais de `limite_min` minutos (0 = nunca atrasada)."""
    if avaliacao is None or limite_min <= 0:
        return False
    return agora - avaliacao.janela_fim > timedelta(minutes=limite_min)


def processar_amostras_novas(
    sessao: Session,
    usuario_id: int,
    momentos_novos: list[datetime],
    agora: datetime,
    ambiente: Ambiente | None = None,
    inferidor: Inferidor | None = None,
) -> ResultadoLote:
    """Avalia as janelas tocadas pelas amostras recém-gravadas e reage. Não faz commit.

    Sem `ambiente`, só avalia (nenhuma ação é executada).
    """
    inferidor = inferidor or InferidorPorRegras()
    regras = repositorio.obter_regras(sessao, usuario_id)
    estado_atual = sessao.get(EstadoAtual, usuario_id)
    anterior = estado_atual.estado

    atualizar_linha_base_se_necessario(sessao, usuario_id, regras, agora)
    base_modelo = repositorio.linha_base_vigente(sessao, usuario_id)
    base = (
        LinhaDeBase(base_modelo.mu, base_modelo.sigma, base_modelo.id) if base_modelo else None
    )

    maquina = MaquinaDeEstados(
        estado_atual.estado,
        estado_atual.seq_subida,
        estado_atual.seq_descida,
        estado_atual.ultima_mudanca,
    )
    ultima = repositorio.ultima_janela_avaliada(sessao, usuario_id)
    duracao = timedelta(minutes=regras.janela_min)
    z_final: float | None = None
    ultima_avaliacao: Avaliacao | None = None

    for inicio in sorted({inicio_da_janela(m, regras.janela_min) for m in momentos_novos}):
        if ultima is not None and inicio <= ultima:
            continue  # janela já avaliada (ou anterior a ela): amostra atrasada é ignorada
        fim = inicio + duracao
        amostras = repositorio.amostras_entre(sessao, usuario_id, inicio, fim)
        if not amostras:
            continue  # amostras já apagadas (ex.: mais antigas que a retenção)
        janela: Janela = montar_janelas(amostras, regras.janela_min)[0]
        if janela.qtd_amostras < regras.min_amostras and not repositorio.existe_amostra_desde(
            sessao, usuario_id, fim
        ):
            continue  # janela ainda aberta: espera mais amostras

        r = inferidor.avaliar(janela, base, maquina, regras)
        ultima_avaliacao = Avaliacao(
            usuario_id=usuario_id,
            linha_base_id=base.id if base else None,
            janela_inicio=janela.inicio,
            janela_fim=janela.fim,
            fc_media=janela.fc_media,
            passos=janela.passos,
            qtd_amostras=janela.qtd_amostras,
            descartada=r.descartada,
            motivo_descarte=r.motivo,
            z=r.z,
            estado=r.estado,
            mudou=r.mudou,
            avaliado_em=agora,
        )
        sessao.add(ultima_avaliacao)
        ultima = inicio
        if not r.descartada:
            z_final = r.z

    estado_atual.estado = maquina.estado
    estado_atual.seq_subida = maquina.seq_subida
    estado_atual.seq_descida = maquina.seq_descida
    estado_atual.ultima_mudanca = maquina.ultima_mudanca

    suspenso_ate = repositorio.acoes_suspensas_ate(sessao, usuario_id)
    suspenso = suspenso_ate is not None and agora < suspenso_ate

    # Etapa 10: amostras guardadas no celular durante um período sem servidor chegam todas
    # de uma vez. A mudança de estado é registrada, mas a casa não age (nem avisa) por um
    # momento que já passou: o celular já avisou sozinho naquela hora.
    atrasada = _janela_atrasada(ultima_avaliacao, agora, obter_config().atraso_max_acao_min)

    acoes: list[ResultadoAcao] = []
    if ambiente is not None and maquina.estado != anterior and not atrasada:
        sessao.flush()  # garante o id da última avaliação para ACAO_EXECUTADA
        acoes = reagir(
            sessao, usuario_id, anterior, maquina.estado, agora,
            ultima_avaliacao.id if ultima_avaliacao else None, ambiente, suspenso,
        )

    notificacao = montar_notificacao(
        maquina.estado, anterior,
        [a.tipo for a in acoes if a.status == SUCESSO],
        repositorio.obter_preferencias(sessao, usuario_id).tipo_som,
        estado_atual.ultima_notificacao, agora, regras.cooldown_notif_min, suspenso,
    )
    if atrasada:
        notificacao = NotificacaoDados(False)
    if notificacao.deve_notificar:
        estado_atual.ultima_notificacao = agora
    return ResultadoLote(anterior, maquina.estado, maquina.estado != anterior, z_final, acoes,
                         notificacao)
