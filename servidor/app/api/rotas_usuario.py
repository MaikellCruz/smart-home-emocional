"""Rotas da etapa 4: estado, autorrelato, preferências, regras, dispositivos, histórico,
"Desfazer", exclusão de dados e modo demonstração.
Etapa 7: "A casa ajudou?", horário de silêncio e exportação dos dados."""

from __future__ import annotations

import uuid
from dataclasses import asdict
import json
from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.erros import ErroApi
from app.api.esquemas import (
    AcaoHistorico,
    AcaoResultado,
    AutorrelatoEntrada,
    AutorrelatoSaida,
    AvaliacaoSaida,
    DemoEstadoEntrada,
    DispositivoSaida,
    EpisodioPendente,
    EpisodioSaida,
    FeedbackEntrada,
    FeedbackSaida,
    PreferenciasEsquema,
    RegrasEsquema,
    RespostaAmostras,
    RespostaAutorrelato,
    RespostaEstado,
    RespostaExclusao,
    RespostaHistorico,
    RespostaRestauracao,
    SilencioEsquema,
    UltimaAmostra,
)
from app.api.rotas import agora, exigir_consentimento, notificacao_saida, usuario_atual
from app.api.seguranca import exigir_token
from app.config import obter_config
from app.inferencia.regras import LEVE, NORMAL, RegrasConfig
from app.persistencia import repositorio
from app.persistencia.banco import obter_sessao
from app.persistencia.modelos import (
    Autorrelato,
    Dispositivo,
    Episodio,
    EstadoAtual,
    Preferencias,
    RegrasConfigModelo,
    Usuario,
)
from app.servicos.acoes import ORDEM, ResultadoAcao, encerrar_episodio
from app.servicos.ambiente import Ambiente, obter_ambiente
from app.servicos.estado import forcar_estado
from app.servicos.notificacao import montar_notificacao

roteador = APIRouter(prefix="/v1", dependencies=[Depends(exigir_token)])


def _acoes_saida(acoes: list[ResultadoAcao]) -> list[AcaoResultado]:
    return [AcaoResultado(tipo=a.tipo, status=a.status, motivo=a.motivo, erro=a.erro)
            for a in acoes]


# ---------- estado atual (painel do app) ----------

@roteador.get("/estado", response_model=RespostaEstado)
def estado_atual(
    sessao: Session = Depends(obter_sessao), usuario: Usuario = Depends(usuario_atual)
) -> RespostaEstado:
    e = sessao.get(EstadoAtual, usuario.id)
    a = repositorio.ultima_amostra(sessao, usuario.id)
    suspenso = repositorio.acoes_suspensas_ate(sessao, usuario.id)
    instante = agora()
    episodio = repositorio.episodio_aberto(sessao, usuario.id)
    base = repositorio.linha_base_vigente(sessao, usuario.id)
    pendente = repositorio.episodio_para_feedback(sessao, usuario.id, instante)
    return RespostaEstado(
        estado=e.estado,
        ultima_mudanca=e.ultima_mudanca,
        ultima_amostra=(UltimaAmostra(momento=a.momento, fc_bpm=a.fc_bpm, passos=a.passos,
                                      recebido_em=a.recebido_em) if a else None),
        calibrado=base is not None,
        pausado=repositorio.obter_preferencias(sessao, usuario.id).pausado,
        acoes_suspensas_ate=suspenso if suspenso and suspenso > agora() else None,
        episodio_em_andamento=episodio is not None,
        consentimento=usuario.consentimento_em is not None,
        modo_demonstracao=obter_config().modo_demonstracao,
        ajustes_ativos=(sorted(repositorio.tipos_executados_com_sucesso(sessao, episodio.id))
                        if episodio else []),
        padrao_bpm=round(base.mu, 1) if base else None,
        feedback_pendente=(EpisodioPendente(id=pendente.id, inicio=pendente.inicio,
                                            fim=pendente.fim, estado_max=pendente.estado_max)
                           if pendente else None),
        em_silencio=repositorio.esta_em_silencio(sessao, usuario.id, instante),
    )


# ---------- autorrelato (UC03, RF08) ----------

@roteador.post("/autorrelato", response_model=RespostaAutorrelato)
def registrar_autorrelato(
    entrada: AutorrelatoEntrada,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> RespostaAutorrelato:
    """O autorrelato prevalece sobre as regras (seção 6.3).

    BEM: estado NORMAL, ambiente restaurado e ações/avisos suspensos por 30 min.
    ESTRESSADO: no mínimo LEVE (aciona as ações de LEVE se o estado era NORMAL).
    """
    exigir_consentimento(usuario)
    instante = agora()
    if entrada.momento > instante + timedelta(minutes=obter_config().tolerancia_futuro_min):
        raise ErroApi(400, "MOMENTO_NO_FUTURO", "O horário do autorrelato está no futuro.",
                      [{"campo": "momento", "problema": "horário no futuro"}])
    sessao.add(Autorrelato(usuario_id=usuario.id, tipo=entrada.tipo, momento=entrada.momento))
    sessao.flush()

    if entrada.tipo == "BEM":
        _, acoes = forcar_estado(sessao, usuario.id, NORMAL, instante, ambiente)
    else:
        atual = sessao.get(EstadoAtual, usuario.id).estado
        alvo = atual if ORDEM[atual] >= ORDEM[LEVE] else LEVE
        _, acoes = forcar_estado(sessao, usuario.id, alvo, instante, ambiente)

    suspenso = repositorio.acoes_suspensas_ate(sessao, usuario.id)
    estado = sessao.get(EstadoAtual, usuario.id).estado
    sessao.commit()
    return RespostaAutorrelato(estado=estado, acoes_suspensas_ate=suspenso,
                               acoes=_acoes_saida(acoes))


# ---------- preferências (UC01, RF07, RF11) ----------

def _preferencias_saida(p: Preferencias) -> PreferenciasEsquema:
    return PreferenciasEsquema(**{k: getattr(p, k) for k in PreferenciasEsquema.model_fields})


@roteador.get("/preferencias", response_model=PreferenciasEsquema)
def ler_preferencias(
    sessao: Session = Depends(obter_sessao), usuario: Usuario = Depends(usuario_atual)
) -> PreferenciasEsquema:
    return _preferencias_saida(sessao.get(Preferencias, usuario.id))


@roteador.put("/preferencias", response_model=PreferenciasEsquema)
def gravar_preferencias(
    entrada: PreferenciasEsquema,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> PreferenciasEsquema:
    if entrada.tipo_som == "ROTINA_ALEXA" and not (entrada.nome_rotina_alexa or "").strip():
        raise ErroApi(422, "ROTINA_SEM_NOME",
                      "Para usar a rotina da Alexa, informe o nome da rotina.",
                      [{"campo": "nome_rotina_alexa", "problema": "obrigatório com ROTINA_ALEXA"}])
    p = sessao.get(Preferencias, usuario.id)
    for campo, valor in entrada.model_dump().items():
        setattr(p, campo, valor)
    sessao.commit()
    return _preferencias_saida(p)


# ---------- regras (RNF03) ----------

@roteador.get("/regras", response_model=RegrasEsquema)
def ler_regras(
    sessao: Session = Depends(obter_sessao), usuario: Usuario = Depends(usuario_atual)
) -> RegrasEsquema:
    return RegrasEsquema(**asdict(repositorio.obter_regras(sessao, usuario.id)))


@roteador.put("/regras", response_model=RegrasEsquema)
def gravar_regras(
    entrada: RegrasEsquema,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> RegrasEsquema:
    problemas = RegrasConfig(**entrada.model_dump()).validar()
    if problemas:
        raise ErroApi(422, "REGRAS_INCOERENTES", "Os parâmetros das regras são incoerentes.",
                      [{"problema": p} for p in problemas])
    m = sessao.get(RegrasConfigModelo, usuario.id)
    for campo, valor in entrada.model_dump().items():
        setattr(m, campo, valor)
    sessao.commit()
    return entrada


# ---------- dispositivos ----------

@roteador.get("/dispositivos", response_model=list[DispositivoSaida])
def listar_dispositivos(
    sessao: Session = Depends(obter_sessao), usuario: Usuario = Depends(usuario_atual)
) -> list[DispositivoSaida]:
    """Lista os aparelhos sem expor o entity_id do Home Assistant."""
    ds = sessao.scalars(
        select(Dispositivo).where(Dispositivo.usuario_id == usuario.id).order_by(Dispositivo.id)
    ).all()
    return [DispositivoSaida(id=d.id, tipo=d.tipo, nome=d.nome, ativo=d.ativo) for d in ds]


# ---------- histórico (UC05, RF09) ----------

@roteador.get("/historico", response_model=RespostaHistorico)
def historico(
    inicio: str | None = Query(default=None, description="ISO 8601; padrão: 24 h atrás"),
    fim: str | None = Query(default=None, description="ISO 8601; padrão: agora"),
    limite: int = Query(default=500, ge=1, le=5000),
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> RespostaHistorico:
    def ler(valor: str | None, padrao, campo: str):
        if valor is None:
            return padrao
        try:
            d = datetime.fromisoformat(valor)
        except ValueError as e:
            raise ErroApi(400, "REQUISICAO_INVALIDA", "Data inválida.",
                          [{"campo": campo, "problema": "use ISO 8601 com fuso"}]) from e
        if d.tzinfo is None:
            raise ErroApi(400, "REQUISICAO_INVALIDA", "Data sem fuso horário.",
                          [{"campo": campo, "problema": "inclua o fuso (ex.: -03:00)"}])
        return d

    f = ler(fim, agora(), "fim")
    i = ler(inicio, f - timedelta(hours=24), "inicio")
    avaliacoes = repositorio.avaliacoes_entre(sessao, usuario.id, i, f, limite)
    episodios = []
    lista_eps = repositorio.episodios_entre(sessao, usuario.id, i, f)
    respostas = repositorio.feedbacks_de(sessao, [ep.id for ep in lista_eps])
    for ep in lista_eps:
        acoes = [
            AcaoHistorico(
                tipo=a.tipo, restauracao=a.restauracao, sucesso=a.sucesso, erro=a.erro,
                solicitada_em=a.solicitada_em, concluida_em=a.concluida_em,
                duracao_s=round((a.concluida_em - a.solicitada_em).total_seconds(), 3),
            )
            for a in repositorio.acoes_do_episodio(sessao, ep.id)
        ]
        episodios.append(EpisodioSaida(id=ep.id, inicio=ep.inicio, fim=ep.fim,
                                       estado_max=ep.estado_max, restaurado=ep.restaurado,
                                       acoes=acoes, ajudou=respostas.get(ep.id)))
    return RespostaHistorico(
        inicio=i,
        fim=f,
        avaliacoes=[
            AvaliacaoSaida(
                janela_inicio=a.janela_inicio, janela_fim=a.janela_fim,
                fc_media=round(a.fc_media, 1), passos=a.passos, qtd_amostras=a.qtd_amostras,
                descartada=a.descartada, motivo_descarte=a.motivo_descarte,
                z=round(a.z, 2) if a.z is not None else None, estado=a.estado, mudou=a.mudou,
            )
            for a in avaliacoes
        ],
        episodios=episodios,
        autorrelatos=[AutorrelatoSaida(tipo=r.tipo, momento=r.momento)
                      for r in repositorio.autorrelatos_entre(sessao, usuario.id, i, f)],
        do_celular=[{"tipo": it.tipo, "momento": it.momento, "dados": json.loads(it.dados or "{}")}
                    for it in repositorio.itens_do_celular_entre(sessao, usuario.id, i, f)
                    if it.tipo != "AUTORRELATO"],  # relatos já aparecem em "autorrelatos"
    )


# ---------- "Desfazer ambiente" (UC04, RF07) ----------

@roteador.post("/episodios/atual/restaurar", response_model=RespostaRestauracao)
def desfazer_ambiente(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> RespostaRestauracao:
    """Restaura os aparelhos e encerra o episódio, mesmo que o estado continue de estresse.

    Novas ações só acontecem se o estado subir de nível depois disso.
    """
    if repositorio.episodio_aberto(sessao, usuario.id) is None:
        raise ErroApi(409, "SEM_EPISODIO", "Não há ajustes do ambiente em andamento.")
    resultados = encerrar_episodio(sessao, usuario.id, agora(), ambiente)
    sessao.commit()
    return RespostaRestauracao(
        restaurado=all(r.status != "FALHA" for r in resultados),
        resultados=_acoes_saida(resultados),
    )


# ---------- "A casa ajudou?" (eficácia percebida) ----------

@roteador.post("/episodios/{episodio_id}/feedback", response_model=FeedbackSaida)
def responder_feedback(
    episodio_id: int,
    entrada: FeedbackEntrada,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> FeedbackSaida:
    """Registra (ou troca) a resposta do usuário sobre um episódio já encerrado."""
    ep = sessao.get(Episodio, episodio_id)
    if ep is None or ep.usuario_id != usuario.id:
        raise ErroApi(404, "EPISODIO_NAO_ENCONTRADO", "Episódio não encontrado.")
    if ep.fim is None:
        raise ErroApi(409, "EPISODIO_EM_ANDAMENTO",
                      "O episódio ainda não terminou; responda depois que a casa voltar ao normal.")
    f = repositorio.gravar_feedback(sessao, ep, entrada.ajudou, agora())
    sessao.commit()
    return FeedbackSaida(episodio_id=ep.id, ajudou=f.ajudou, respondido_em=f.respondido_em)


# ---------- horário de silêncio ----------

def _silencio_saida(h) -> SilencioEsquema:
    return SilencioEsquema(ativo=h.ativo, inicio=h.inicio.strftime("%H:%M"),
                           fim=h.fim.strftime("%H:%M"))


@roteador.get("/silencio", response_model=SilencioEsquema)
def ler_silencio(
    sessao: Session = Depends(obter_sessao), usuario: Usuario = Depends(usuario_atual)
) -> SilencioEsquema:
    h = repositorio.obter_silencio(sessao, usuario.id)
    sessao.commit()
    return _silencio_saida(h)


@roteador.put("/silencio", response_model=SilencioEsquema)
def gravar_silencio(
    entrada: SilencioEsquema,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> SilencioEsquema:
    """Durante o silêncio: sem luz nem fala da Alexa; o ar e a notificação continuam."""
    inicio = time.fromisoformat(entrada.inicio)
    fim = time.fromisoformat(entrada.fim)
    if inicio == fim:
        raise ErroApi(422, "SILENCIO_INVALIDO", "Início e fim do silêncio não podem ser iguais.",
                      [{"campo": "fim", "problema": "igual ao início"}])
    h = repositorio.obter_silencio(sessao, usuario.id)
    h.ativo, h.inicio, h.fim = entrada.ativo, inicio, fim
    sessao.commit()
    return _silencio_saida(h)


# ---------- exportação dos dados (LGPD, art. 18, V: portabilidade) ----------

@roteador.get("/dados/exportar")
def exportar_dados(
    sessao: Session = Depends(obter_sessao), usuario: Usuario = Depends(usuario_atual)
) -> dict:
    """Devolve, em JSON, tudo o que o servidor guarda sobre o usuário."""
    return {"gerado_em": agora(), "formato": "smart-home-emocional/1",
            **repositorio.exportar_dados(sessao, usuario.id)}


# ---------- exclusão de dados (LGPD, T08) ----------

@roteador.delete("/dados", response_model=RespostaExclusao)
def excluir_dados(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> RespostaExclusao:
    """Apaga amostras, avaliações, linhas de base, autorrelatos e episódios do usuário.

    Antes, devolve o ambiente ao estado anterior se houver ajustes em andamento.
    Preferências, regras, dispositivos e consentimento são mantidos.
    """
    if repositorio.episodio_aberto(sessao, usuario.id) is not None:
        encerrar_episodio(sessao, usuario.id, agora(), ambiente)
        sessao.flush()
    contagem = repositorio.excluir_dados(sessao, usuario.id)
    sessao.commit()
    return RespostaExclusao(excluido=True, contagem=contagem)


# ---------- modo demonstração (seção 12.3; só com MODO_DEMONSTRACAO=true) ----------

@roteador.post("/demo/estado", response_model=RespostaAmostras)
def demo_forcar_estado(
    entrada: DemoEstadoEntrada,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> RespostaAmostras:
    """Força o estado para mostrar a reação do sistema sem esperar o relógio.

    Executa as mesmas ações e devolve a mesma resposta (com notificação) de um envio de
    amostras. Não grava amostras nem avaliações; o app deve indicar que é demonstração.
    """
    if not obter_config().modo_demonstracao:
        raise ErroApi(404, "NAO_ENCONTRADO", "Modo demonstração desligado.")
    exigir_consentimento(usuario)
    instante = agora()
    anterior, acoes = forcar_estado(sessao, usuario.id, entrada.estado, instante, ambiente)
    e = sessao.get(EstadoAtual, usuario.id)
    n = montar_notificacao(
        e.estado, anterior, [a.tipo for a in acoes if a.status == "SUCESSO"],
        repositorio.obter_preferencias(sessao, usuario.id).tipo_som,
        e.ultima_notificacao, instante, 0, forcar=e.estado != anterior,
    )
    if n.deve_notificar:
        e.ultima_notificacao = instante
    sessao.commit()
    return RespostaAmostras(
        lote_id=uuid.uuid4(), recebidas=0, duplicadas=0, avaliado_em=instante,
        estado=e.estado, estado_anterior=anterior, mudou=e.estado != anterior, z=None,
        acoes=_acoes_saida(acoes), notificacao=notificacao_saida(n),
    )
