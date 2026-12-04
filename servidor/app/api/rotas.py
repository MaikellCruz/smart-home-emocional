"""Rotas da versão 1 da API (etapa 1: saúde, consentimento e amostras)."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.erros import ErroApi
from app.api.esquemas import (
    ConsentimentoEntrada,
    LoteAmostras,
    Notificacao,
    RespostaAmostras,
    RespostaConsentimento,
    RespostaSaude,
)
from app.api.seguranca import exigir_token
from app.config import obter_config
from app.persistencia import repositorio
from app.persistencia.banco import obter_sessao
from app.persistencia.modelos import EstadoAtual, Usuario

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
) -> RespostaAmostras:
    """Recebe um lote de amostras e devolve o estado atual.

    Etapa 1: valida, grava sem duplicar e devolve o estado guardado.
    A avaliação pelas regras e a atuação entram nas etapas 2 a 4.
    """
    if usuario.consentimento_em is None:
        raise ErroApi(
            403,
            "SEM_CONSENTIMENTO",
            "O usuário ainda não deu consentimento para a coleta dos dados.",
        )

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

    recebidas, duplicadas = repositorio.gravar_amostras(
        sessao,
        usuario.id,
        [(a.momento, a.fc_bpm, a.passos) for a in lote.amostras],
        recebido_em,
    )
    estado = sessao.get(EstadoAtual, usuario.id)
    sessao.commit()

    estado_txt = estado.estado if estado else "NORMAL"
    return RespostaAmostras(
        lote_id=lote.lote_id,
        recebidas=recebidas,
        duplicadas=duplicadas,
        avaliado_em=agora(),
        estado=estado_txt,
        estado_anterior=estado_txt,
        mudou=False,
        z=None,
        acoes=[],
        notificacao=Notificacao(deve_notificar=False),
    )
