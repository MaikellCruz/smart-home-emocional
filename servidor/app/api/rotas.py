"""Rotas principais da API v1: saúde, consentimento, amostras e calibração."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.erros import ErroApi
from app.api.esquemas import (
    AcaoResultado,
    BotaoNotificacao,
    CalibracaoEntrada,
    ConsentimentoEntrada,
    LoteAmostras,
    Notificacao,
    RespostaAmostras,
    RespostaCalibracao,
    RespostaConsentimento,
    RespostaLinhaBaseAtual,
    RespostaSaude,
)
from app.api.seguranca import exigir_token
from app.config import obter_config
from app.inferencia.janelas import CalibracaoInsuficiente, calcular_linha_base, montar_janelas
from app.persistencia import repositorio
from app.persistencia.banco import obter_sessao
from app.persistencia.modelos import LinhaBase, Usuario
from app.servicos.ambiente import Ambiente, obter_ambiente
from app.servicos.avaliacao import processar_amostras_novas
from app.servicos.notificacao import NotificacaoDados

roteador_publico = APIRouter(prefix="/v1")
roteador = APIRouter(prefix="/v1", dependencies=[Depends(exigir_token)])


def agora() -> datetime:
    """Instante atual com o fuso do computador (ex.: -03:00)."""
    return datetime.now(timezone.utc).astimezone()


def usuario_atual(sessao: Session = Depends(obter_sessao)) -> Usuario:
    usuario = repositorio.obter_usuario(sessao)
    if usuario is None:  # só acontece se o banco for apagado com o servidor rodando
        raise ErroApi(500, "USUARIO_INEXISTENTE", "Usuário do sistema não encontrado.")
    return usuario


def notificacao_saida(n: NotificacaoDados) -> Notificacao:
    return Notificacao(
        deve_notificar=n.deve_notificar,
        titulo=n.titulo,
        mensagem=n.mensagem,
        botoes=[BotaoNotificacao(id=b.id, rotulo=b.rotulo) for b in n.botoes],
    )


def exigir_consentimento(usuario: Usuario) -> None:
    if usuario.consentimento_em is None:
        raise ErroApi(
            403,
            "SEM_CONSENTIMENTO",
            "O usuário ainda não deu consentimento para a coleta dos dados.",
        )


@roteador_publico.get("/saude", response_model=RespostaSaude)
def saude(sessao: Session = Depends(obter_sessao)) -> RespostaSaude:
    """Verificação simples, sem token: o app usa para testar o endereço do servidor."""
    try:
        sessao.execute(text("SELECT 1"))
        banco = "ok"
    except Exception:  # noqa: BLE001 - qualquer falha de banco vira "falha"
        banco = "falha"
    return RespostaSaude(status="ok", banco=banco)


@roteador.post("/consentimento", response_model=RespostaConsentimento)
def registrar_consentimento(
    entrada: ConsentimentoEntrada,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> RespostaConsentimento:
    """Registra (aceito=true) ou revoga (aceito=false) o consentimento."""
    usuario.consentimento_em = agora() if entrada.aceito else None
    sessao.commit()
    return RespostaConsentimento(
        aceito=usuario.consentimento_em is not None,
        consentimento_em=usuario.consentimento_em,
    )


@roteador.post("/amostras", response_model=RespostaAmostras)
def receber_amostras(
    lote: LoteAmostras,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> RespostaAmostras:
    """Recebe um lote de amostras, avalia as janelas novas e devolve o estado.

    Grava sem duplicar, aplica as regras e, se o estado mudou, aciona ou restaura os
    aparelhos (falha de aparelho não gera erro HTTP: vai na lista de ações).
    A notificação vem pronta: o app só exibe (e só se deve_notificar for true).
    """
    exigir_consentimento(usuario)

    recebido_em = agora()
    limite = recebido_em + timedelta(minutes=obter_config().tolerancia_futuro_min)
    futuras = [i for i, a in enumerate(lote.amostras) if a.momento > limite]
    if futuras:
        raise ErroApi(
            400,
            "MOMENTO_NO_FUTURO",
            "Há amostras com horário no futuro. Confira o relógio do celular.",
            [{"campo": f"amostras.{i}.momento", "problema": "horário no futuro"} for i in futuras],
        )

    # Retenção: apaga as amostras brutas antigas antes de gravar o lote novo.
    repositorio.apagar_amostras_antigas(
        sessao, usuario.id, recebido_em - timedelta(days=obter_config().retencao_dias)
    )
    gravados, duplicadas = repositorio.gravar_amostras(
        sessao,
        usuario.id,
        [(a.momento, a.fc_bpm, a.passos) for a in lote.amostras],
        recebido_em,
    )
    resultado = processar_amostras_novas(sessao, usuario.id, gravados, agora(), ambiente)
    sessao.commit()

    return RespostaAmostras(
        lote_id=lote.lote_id,
        recebidas=len(gravados),
        duplicadas=duplicadas,
        avaliado_em=agora(),
        estado=resultado.estado,
        estado_anterior=resultado.estado_anterior,
        mudou=resultado.mudou,
        z=round(resultado.z, 2) if resultado.z is not None else None,
        acoes=[
            AcaoResultado(tipo=a.tipo, status=a.status, motivo=a.motivo, erro=a.erro)
            for a in resultado.acoes
        ],
        notificacao=notificacao_saida(resultado.notificacao),
    )


@roteador.post("/calibracao", response_model=RespostaCalibracao)
def calibrar(
    entrada: CalibracaoEntrada,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> RespostaCalibracao:
    """Calcula a linha de base (mu, sigma) a partir de um período de repouso (UC02, RF12)."""
    exigir_consentimento(usuario)
    if entrada.inicio >= entrada.fim:
        raise ErroApi(
            400,
            "PERIODO_INVALIDO",
            "O início do período deve ser anterior ao fim.",
            [{"campo": "inicio", "problema": "deve ser anterior a fim"}],
        )
    regras = repositorio.obter_regras(sessao, usuario.id)
    amostras = repositorio.amostras_entre(sessao, usuario.id, entrada.inicio, entrada.fim)
    try:
        r = calcular_linha_base(montar_janelas(amostras, regras.janela_min), regras)
    except CalibracaoInsuficiente as e:
        raise ErroApi(
            422,
            e.codigo,
            e.mensagem,
            [{"janelas_validas": e.validas, "janelas_descartadas": e.descartadas}],
        ) from e
    base = LinhaBase(
        usuario_id=usuario.id,
        mu=r.mu,
        sigma=r.sigma,
        n_janelas=r.n_janelas,
        origem="CALIBRACAO",
        vigente_desde=agora(),
    )
    sessao.add(base)
    sessao.commit()
    return RespostaCalibracao(
        mu=round(base.mu, 2),
        sigma=round(base.sigma, 2),
        n_janelas=base.n_janelas,
        origem="CALIBRACAO",
        vigente_desde=base.vigente_desde,
    )


@roteador.get("/calibracao", response_model=RespostaLinhaBaseAtual)
def linha_base_atual(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> RespostaLinhaBaseAtual:
    """Linha de base vigente, para a tela de calibração do app."""
    base = repositorio.linha_base_vigente(sessao, usuario.id)
    if base is None:
        return RespostaLinhaBaseAtual(calibrado=False)
    return RespostaLinhaBaseAtual(
        calibrado=True,
        mu=round(base.mu, 2),
        sigma=round(base.sigma, 2),
        n_janelas=base.n_janelas,
        origem=base.origem,
        vigente_desde=base.vigente_desde,
    )
