"""Conta e login (etapa 9): criar conta, entrar, recuperar a senha, sessões e Google.

Regras de segurança:
- senha e códigos de recuperação guardados só como hash scrypt com sal;
- 5 tentativas erradas (senha ou código) bloqueiam por 15 minutos;
- mensagens de erro iguais para e-mail inexistente e senha errada;
- trocar ou redefinir a senha encerra as outras sessões;
- criar a primeira conta exige o código de acesso do servidor (API_TOKEN, no QR).
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.erros import ErroApi
from app.api.esquemas import (
    CodigosSaida,
    ConfirmarSenhaEntrada,
    ContaSaida,
    CriarContaEntrada,
    EntrarEntrada,
    EstadoConta,
    RecuperarCodigoEntrada,
    RecuperarGoogleEntrada,
    RespostaLogin,
    SessaoSaida,
    TrocarSenhaEntrada,
    VincularGoogleEntrada,
)
from app.api.rotas import usuario_atual
from app.api.seguranca import exigir_token_da_instalacao, sessao_atual
from app.config import obter_config
from app.persistencia import contas
from app.persistencia.banco import obter_sessao
from app.persistencia.modelos import Conta, SessaoApp, Usuario
from app.seguranca import senhas
from app.seguranca.google import ErroGoogle, VerificadorGoogle, VerificadorTokeninfo

roteador_conta = APIRouter(prefix="/v1/conta")

# Hash de uma senha qualquer: conferido quando o e-mail não existe, para a resposta levar o
# mesmo tempo (não dá para descobrir quais e-mails têm conta pelo tempo de resposta).
_HASH_FALSO = senhas.gerar_hash("senha-que-nao-existe-1")


def agora() -> datetime:
    return datetime.now(timezone.utc)


def obter_verificador_google() -> VerificadorGoogle | None:
    """Dependência (os testes trocam por um verificador simulado)."""
    cid = obter_config().google_client_id
    return VerificadorTokeninfo(cid) if cid else None


def _exigir_senha_boa(senha: str) -> None:
    problemas = senhas.problemas_da_senha(senha)
    if problemas:
        raise ErroApi(422, "SENHA_FRACA", "A senha precisa ter " + " e ".join(problemas) + ".",
                      [{"campo": "senha", "problema": p} for p in problemas])


def _exigir_nao_bloqueada(conta: Conta, instante: datetime) -> None:
    if contas.bloqueada(conta, instante):
        minutos = max(1, int((conta.bloqueado_ate - instante).total_seconds() // 60) + 1)
        raise ErroApi(429, "MUITAS_TENTATIVAS",
                      f"Muitas tentativas erradas. Tente de novo em {minutos} min.",
                      [{"campo": "minutos", "problema": str(minutos)}])


def _redefinir(sessao: Session, conta: Conta, nova: str, aparelho: str, instante: datetime) -> str:
    conta.senha_hash = senhas.gerar_hash(nova)
    conta.senha_trocada_em = instante
    contas.registrar_acerto(conta)
    contas.encerrar_sessoes(sessao, conta.usuario_id)
    return contas.abrir_sessao(sessao, conta.usuario_id, aparelho, instante, obter_config().sessao_dias)


def _verificar_google(verificador: VerificadorGoogle | None, id_token: str):
    if verificador is None:
        raise ErroApi(503, "GOOGLE_NAO_CONFIGURADO",
                      "A recuperação com o Google não está configurada neste servidor.")
    try:
        return verificador.verificar(id_token)
    except ErroGoogle as e:
        raise ErroApi(401, "GOOGLE_INVALIDO", "Não foi possível confirmar a conta Google.",
                      [{"campo": "id_token", "problema": str(e)}]) from e


# ---------- públicas ----------

@roteador_conta.get("/estado", response_model=EstadoConta)
def estado_conta(sessao: Session = Depends(obter_sessao)) -> EstadoConta:
    cid = obter_config().google_client_id
    return EstadoConta(existe=contas.existe_conta(sessao), google_disponivel=bool(cid),
                       google_client_id=cid or None)


@roteador_conta.post("/criar", response_model=RespostaLogin, status_code=201,
                     dependencies=[Depends(exigir_token_da_instalacao)])
def criar_conta(
    entrada: CriarContaEntrada,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> RespostaLogin:
    if contas.existe_conta(sessao):
        raise ErroApi(409, "CONTA_EXISTE", "Já existe uma conta neste servidor. Entre com ela.")
    _exigir_senha_boa(entrada.senha)
    t = agora()
    sessao.add(Conta(usuario_id=usuario.id, nome=entrada.nome.strip(), email=entrada.email.strip().lower(),
                     senha_hash=senhas.gerar_hash(entrada.senha), criada_em=t, senha_trocada_em=t,
                     falhas=0))
    sessao.flush()
    codigos = contas.novos_codigos(sessao, usuario.id, t)
    token = contas.abrir_sessao(sessao, usuario.id, entrada.aparelho, t, obter_config().sessao_dias)
    sessao.commit()
    return RespostaLogin(token=token, nome=entrada.nome.strip(), email=entrada.email.strip().lower(),
                         codigos=codigos, codigos_restantes=len(codigos))


@roteador_conta.post("/entrar", response_model=RespostaLogin)
def entrar(entrada: EntrarEntrada, sessao: Session = Depends(obter_sessao)) -> RespostaLogin:
    t = agora()
    conta = contas.conta_por_email(sessao, entrada.email)
    if conta is None:
        senhas.conferir(entrada.senha, _HASH_FALSO)
        raise ErroApi(401, "CREDENCIAIS_INVALIDAS", "E-mail ou senha incorretos.")
    _exigir_nao_bloqueada(conta, t)
    if not senhas.conferir(entrada.senha, conta.senha_hash):
        contas.registrar_falha(conta, t)
        sessao.commit()
        raise ErroApi(401, "CREDENCIAIS_INVALIDAS", "E-mail ou senha incorretos.")
    contas.registrar_acerto(conta)
    token = contas.abrir_sessao(sessao, conta.usuario_id, entrada.aparelho, t, obter_config().sessao_dias)
    sessao.commit()
    return RespostaLogin(token=token, nome=conta.nome, email=conta.email,
                         codigos_restantes=contas.codigos_restantes(sessao, conta.usuario_id))


@roteador_conta.post("/recuperar/codigo", response_model=RespostaLogin)
def recuperar_com_codigo(entrada: RecuperarCodigoEntrada,
                         sessao: Session = Depends(obter_sessao)) -> RespostaLogin:
    t = agora()
    conta = contas.conta_por_email(sessao, entrada.email)
    if conta is None:
        senhas.conferir(entrada.codigo, _HASH_FALSO)
        raise ErroApi(401, "CODIGO_INVALIDO", "E-mail ou código de recuperação incorretos.")
    _exigir_nao_bloqueada(conta, t)
    _exigir_senha_boa(entrada.nova_senha)
    if not contas.usar_codigo(sessao, conta.usuario_id, entrada.codigo, t):
        contas.registrar_falha(conta, t)
        sessao.commit()
        raise ErroApi(401, "CODIGO_INVALIDO", "E-mail ou código de recuperação incorretos.")
    token = _redefinir(sessao, conta, entrada.nova_senha, entrada.aparelho, t)
    sessao.commit()
    return RespostaLogin(token=token, nome=conta.nome, email=conta.email,
                         codigos_restantes=contas.codigos_restantes(sessao, conta.usuario_id))


@roteador_conta.post("/recuperar/google", response_model=RespostaLogin)
def recuperar_com_google(
    entrada: RecuperarGoogleEntrada,
    sessao: Session = Depends(obter_sessao),
    verificador: VerificadorGoogle | None = Depends(obter_verificador_google),
) -> RespostaLogin:
    _exigir_senha_boa(entrada.nova_senha)
    identidade = _verificar_google(verificador, entrada.id_token)
    conta = contas.conta_por_google(sessao, identidade.sub)
    if conta is None:
        raise ErroApi(422, "GOOGLE_NAO_VINCULADO",
                      "Esta conta Google não está vinculada. Use um código de recuperação.")
    t = agora()
    token = _redefinir(sessao, conta, entrada.nova_senha, entrada.aparelho, t)
    sessao.commit()
    return RespostaLogin(token=token, nome=conta.nome, email=conta.email,
                         codigos_restantes=contas.codigos_restantes(sessao, conta.usuario_id))


# ---------- com sessão ----------

def _conta(sessao: Session, s: SessaoApp) -> Conta:
    conta = contas.conta_do_usuario(sessao, s.usuario_id)
    if conta is None:
        raise ErroApi(401, "SESSAO_INVALIDA", "Entre com seu e-mail e senha.")
    return conta


@roteador_conta.get("", response_model=ContaSaida)
def ler_conta(sessao: Session = Depends(obter_sessao), s: SessaoApp = Depends(sessao_atual)) -> ContaSaida:
    conta = _conta(sessao, s)
    lista = contas.sessoes_ativas(sessao, conta.usuario_id, agora())
    return ContaSaida(
        nome=conta.nome, email=conta.email, google_email=conta.google_email,
        codigos_restantes=contas.codigos_restantes(sessao, conta.usuario_id),
        sessoes=[SessaoSaida(id=x.id, aparelho=x.aparelho, criada_em=x.criada_em,
                             ultimo_uso=x.ultimo_uso, atual=x.id == s.id) for x in lista])


@roteador_conta.post("/senha", status_code=204)
def trocar_senha(entrada: TrocarSenhaEntrada, sessao: Session = Depends(obter_sessao),
                 s: SessaoApp = Depends(sessao_atual)) -> None:
    conta = _conta(sessao, s)
    t = agora()
    _exigir_nao_bloqueada(conta, t)
    if not senhas.conferir(entrada.senha_atual, conta.senha_hash):
        contas.registrar_falha(conta, t)
        sessao.commit()
        raise ErroApi(401, "CREDENCIAIS_INVALIDAS", "A senha atual está incorreta.")
    _exigir_senha_boa(entrada.nova_senha)
    conta.senha_hash, conta.senha_trocada_em = senhas.gerar_hash(entrada.nova_senha), t
    contas.registrar_acerto(conta)
    contas.encerrar_sessoes(sessao, conta.usuario_id, exceto_id=s.id)  # este aparelho continua
    sessao.commit()


@roteador_conta.post("/codigos", response_model=CodigosSaida)
def gerar_novos_codigos(entrada: ConfirmarSenhaEntrada, sessao: Session = Depends(obter_sessao),
                        s: SessaoApp = Depends(sessao_atual)) -> CodigosSaida:
    conta = _conta(sessao, s)
    t = agora()
    _exigir_nao_bloqueada(conta, t)
    if not senhas.conferir(entrada.senha, conta.senha_hash):
        contas.registrar_falha(conta, t)
        sessao.commit()
        raise ErroApi(401, "CREDENCIAIS_INVALIDAS", "Senha incorreta.")
    contas.registrar_acerto(conta)
    codigos = contas.novos_codigos(sessao, conta.usuario_id, t)
    sessao.commit()
    return CodigosSaida(codigos=codigos)


@roteador_conta.post("/google", response_model=ContaSaida)
def vincular_google(
    entrada: VincularGoogleEntrada,
    sessao: Session = Depends(obter_sessao),
    s: SessaoApp = Depends(sessao_atual),
    verificador: VerificadorGoogle | None = Depends(obter_verificador_google),
) -> ContaSaida:
    conta = _conta(sessao, s)
    identidade = _verificar_google(verificador, entrada.id_token)
    outra = contas.conta_por_google(sessao, identidade.sub)
    if outra is not None and outra.usuario_id != conta.usuario_id:
        raise ErroApi(409, "GOOGLE_JA_VINCULADO", "Esta conta Google já está vinculada a outra conta.")
    conta.google_sub, conta.google_email = identidade.sub, identidade.email
    sessao.commit()
    return ler_conta(sessao, s)


@roteador_conta.delete("/google", response_model=ContaSaida)
def desvincular_google(sessao: Session = Depends(obter_sessao),
                       s: SessaoApp = Depends(sessao_atual)) -> ContaSaida:
    conta = _conta(sessao, s)
    conta.google_sub = conta.google_email = None
    sessao.commit()
    return ler_conta(sessao, s)


@roteador_conta.delete("/sessoes/{sessao_id}", status_code=204)
def encerrar_sessao(sessao_id: int, sessao: Session = Depends(obter_sessao),
                    s: SessaoApp = Depends(sessao_atual)) -> None:
    alvo = sessao.get(SessaoApp, sessao_id)
    if alvo is None or alvo.usuario_id != s.usuario_id:
        raise ErroApi(404, "SESSAO_NAO_ENCONTRADA", "Aparelho não encontrado.")
    alvo.encerrada = True
    sessao.commit()


@roteador_conta.post("/sair", status_code=204)
def sair(sessao: Session = Depends(obter_sessao), s: SessaoApp = Depends(sessao_atual)) -> None:
    s.encerrada = True
    sessao.commit()
