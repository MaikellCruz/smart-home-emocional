"""Reação do ambiente às mudanças de estado (seções 5.3, passo 6, e 5.4 da especificação).

- Subida de nível (NORMAL→LEVE, LEVE→ELEVADO): a PoliticaDeAcoes decide; o
  GerenciadorAtuadores executa. Ação já feita com sucesso no episódio não é repetida.
- Antes da primeira ação em cada aparelho do episódio, o estado dele é guardado (SNAPSHOT).
- Volta a NORMAL (ou "Desfazer"): o episódio é encerrado e os aparelhos restaurados,
  exceto os que o usuário alterou manualmente.
Nada aqui faz commit; quem chama decide.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.acoes.politica import PoliticaDeAcoes
from app.atuadores.gerenciador import FALHA, IGNORADA, SUCESSO, ItemRestauracao, Tarefa
from app.clima.erros import ErroClima
from app.inferencia.regras import ELEVADO, LEVE, NORMAL
from app.persistencia import repositorio
from app.persistencia.modelos import AcaoExecutada, Dispositivo, Episodio, Snapshot
from app.servicos.ambiente import Ambiente

ORDEM = {NORMAL: 0, LEVE: 1, ELEVADO: 2}
SEM_HA = "Home Assistant não configurado"


@dataclass
class ResultadoAcao:
    tipo: str
    status: str  # SUCESSO, FALHA, IGNORADA
    motivo: str | None = None
    erro: str | None = None


def reagir(
    sessao: Session,
    usuario_id: int,
    anterior: str,
    estado: str,
    agora: datetime,
    avaliacao_id: int | None,
    ambiente: Ambiente,
    suspenso: bool = False,
) -> list[ResultadoAcao]:
    if estado == NORMAL:
        return encerrar_episodio(sessao, usuario_id, agora, ambiente) if anterior != NORMAL else []
    if ORDEM[estado] <= ORDEM[anterior]:
        return []  # manteve ou desceu de nível sem voltar ao normal: nada novo a fazer
    if suspenso:
        return []  # o usuário disse "Estou bem" há menos de 30 min

    prefs = repositorio.obter_preferencias(sessao, usuario_id)
    disps = repositorio.dispositivos_ativos(sessao, usuario_id)

    temp: float | None = None
    if estado == ELEVADO and prefs.ar_ativo and not prefs.pausado and "AR" in disps:
        try:
            temp = ambiente.clima.temperatura_atual() if ambiente.clima else None
        except ErroClima:
            temp = None  # decide sem o clima (o ar fica IGNORADO, com o motivo)

    silencio = repositorio.esta_em_silencio(sessao, usuario_id, agora)
    planejadas = PoliticaDeAcoes().decidir(estado, prefs, temp, set(disps), silencio=silencio)
    resultados = [ResultadoAcao(p.tipo, IGNORADA, motivo=p.motivo)
                  for p in planejadas if not p.executar]
    a_executar = [p for p in planejadas if p.executar]
    if not a_executar:
        return resultados

    episodio = repositorio.episodio_aberto(sessao, usuario_id)
    if episodio is not None:
        if ORDEM[estado] > ORDEM[episodio.estado_max]:
            episodio.estado_max = estado
        feitas = repositorio.tipos_executados_com_sucesso(sessao, episodio.id)
        a_executar = [p for p in a_executar if p.tipo not in feitas]
        if not a_executar:
            return resultados
    else:
        episodio = Episodio(usuario_id=usuario_id, inicio=agora, estado_max=estado,
                            restaurado=False)
        sessao.add(episodio)
        sessao.flush()

    com_snapshot = repositorio.dispositivos_com_snapshot(sessao, episodio.id)
    tarefas: list[tuple[Dispositivo, dict, Tarefa]] = []
    for p in a_executar:
        d = disps[p.tipo]
        atuador = ambiente.atuador(p.tipo, d.entity_id)
        if atuador is None:
            resultados.append(ResultadoAcao(p.tipo, FALHA, erro=SEM_HA))
            continue
        tarefas.append((d, p.parametros, Tarefa(p.tipo, atuador, p.parametros,
                                                capturar=d.id not in com_snapshot)))

    execucoes = ambiente.gerenciador.executar([t for _, _, t in tarefas])
    for (d, parametros, _), ex in zip(tarefas, execucoes, strict=True):
        if ex.snapshot is not None:
            sessao.add(Snapshot(episodio_id=episodio.id, dispositivo_id=d.id,
                                estado_json=ex.snapshot, capturado_em=ex.solicitada_em))
        sessao.add(AcaoExecutada(
            episodio_id=episodio.id, dispositivo_id=d.id, avaliacao_id=avaliacao_id,
            tipo=d.tipo, parametros=parametros, restauracao=False,
            solicitada_em=ex.solicitada_em, concluida_em=ex.concluida_em,
            sucesso=ex.status == SUCESSO, erro=ex.erro,
        ))
        resultados.append(ResultadoAcao(d.tipo, ex.status, erro=ex.erro))
    sessao.flush()
    return resultados


def encerrar_episodio(
    sessao: Session, usuario_id: int, agora: datetime, ambiente: Ambiente
) -> list[ResultadoAcao]:
    """Restaura os aparelhos do episódio aberto e o encerra. Sem episódio: nada a fazer."""
    episodio = repositorio.episodio_aberto(sessao, usuario_id)
    if episodio is None:
        return []

    resultados: list[ResultadoAcao] = []
    itens: list[ItemRestauracao] = []
    origem: list[tuple[Snapshot, Dispositivo]] = []
    for snap in repositorio.snapshots_a_restaurar(sessao, episodio.id):
        if not snap.estado_json:
            continue  # ex.: aviso por voz, que não deixa estado
        d = sessao.get(Dispositivo, snap.dispositivo_id)
        comandado = repositorio.ultimos_parametros_ok(sessao, episodio.id, d.id)
        if comandado is None:
            continue  # o comando falhou: não há o que desfazer
        atuador = ambiente.atuador(d.tipo, d.entity_id)
        if atuador is None:
            resultados.append(ResultadoAcao(d.tipo, FALHA, erro=SEM_HA))
            continue
        itens.append(ItemRestauracao(d.tipo, atuador, snap.estado_json, comandado))
        origem.append((snap, d))

    execucoes = ambiente.gerenciador.restaurar(itens)
    for (snap, d), ex in zip(origem, execucoes, strict=True):
        sessao.add(AcaoExecutada(
            episodio_id=episodio.id, dispositivo_id=d.id, avaliacao_id=None,
            tipo=d.tipo, parametros=snap.estado_json, restauracao=True,
            solicitada_em=ex.solicitada_em, concluida_em=ex.concluida_em,
            sucesso=ex.status != FALHA, erro=ex.erro or ex.motivo,
        ))
        if ex.status == SUCESSO:
            snap.restaurado_em = agora
        resultados.append(ResultadoAcao(d.tipo, ex.status, motivo=ex.motivo, erro=ex.erro))

    episodio.fim = agora
    episodio.restaurado = all(r.status != FALHA for r in resultados)
    sessao.flush()
    return resultados
