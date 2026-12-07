"""Rotas do assistente de primeira configuração (etapa 8).

O app guarda no servidor o endereço e a chave do Home Assistant, lista os aparelhos que o
Home Assistant já conhece, testa um aparelho e grava a escolha (luminária, ar e Alexa).
Parear um aparelho NOVO continua sendo feito no próprio Home Assistant (Tuya, LG ThinQ,
Alexa Devices): isso exige o login de cada fabricante.

Também serve a página /pareamento, com um código QR (endereço do servidor + código de
acesso) para o app ler. A página só abre no próprio computador do servidor.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.erros import ErroApi
from app.api.esquemas import (
    AparelhoHA,
    CasaHAEntrada,
    CasaHASaida,
    EscolhaAparelhos,
    RespostaAparelhos,
    TesteAparelhoEntrada,
    TesteAparelhoSaida,
)
from app.api.rotas import usuario_atual
from app.api.seguranca import exigir_token
from app.atuadores.atuadores import AtuadorArCondicionado, AtuadorLuz
from app.atuadores.erros import ErroHomeAssistant
from app.atuadores.interface import ClienteHA
from app.config import obter_config
from app.persistencia import repositorio
from app.persistencia.banco import obter_sessao
from app.persistencia.modelos import ConfigCasa, Usuario
from app.servicos.ambiente import Ambiente, obter_ambiente

roteador_casa = APIRouter(prefix="/v1/casa", dependencies=[Depends(exigir_token)])

# domínio do Home Assistant → papel no sistema
DOMINIOS = {"light": "LUZ", "climate": "AR", "notify": "VOZ"}
PREFIXOS = {"LUZ": "light.", "AR": "climate.", "VOZ": "notify."}
FRASE_TESTE_VOZ = "Olá! Eu sou a sua casa. Está tudo certo por aqui."
# Pausa do teste da luz (apaga e acende). Muitas lâmpadas Tuya ignoram o comando "flash".
PAUSA_TESTE_LUZ_S = 1.5
# Pausa do teste do ar: a nuvem da LG leva alguns segundos para repassar cada comando.
PAUSA_TESTE_AR_S = 6.0


def _fabrica_padrao(url: str, token: str) -> ClienteHA:
    from app.atuadores.cliente_ha import ClienteHomeAssistant

    return ClienteHomeAssistant(url, token, obter_config().ha_timeout_s)


def obter_fabrica_ha() -> Callable[[str, str], ClienteHA]:
    """Dependência (os testes trocam por um Home Assistant simulado)."""
    return _fabrica_padrao


def _config(sessao: Session, usuario_id: int) -> ConfigCasa:
    c = sessao.get(ConfigCasa, usuario_id)
    if c is None:
        c = ConfigCasa(usuario_id=usuario_id, aparelhos_pelo_app=False)
        sessao.add(c)
        sessao.flush()
    return c


def _exigir_ha(ambiente: Ambiente) -> ClienteHA:
    if ambiente.ha is None:
        raise ErroApi(409, "SEM_HOME_ASSISTANT", "Configure o Home Assistant primeiro.")
    return ambiente.ha


def _erro_ha(e: ErroHomeAssistant) -> ErroApi:
    texto = str(e)
    codigo = "HA_CHAVE_INVALIDA" if "token" in texto else "HA_INACESSIVEL"
    mensagem = ("A chave de acesso do Home Assistant foi recusada." if codigo == "HA_CHAVE_INVALIDA"
                else "Não foi possível falar com o Home Assistant. Confira o endereço e a rede.")
    return ErroApi(422, codigo, mensagem, [{"campo": "ha", "problema": texto}])


# ---------- Home Assistant ----------

@roteador_casa.get("/ha", response_model=CasaHASaida)
def ler_ha(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> CasaHASaida:
    c = sessao.get(ConfigCasa, usuario.id)
    if c is not None and c.ha_url and c.ha_token:
        return CasaHASaida(configurado=True, url=c.ha_url, origem="app")
    cfg = obter_config()
    if cfg.ha_url and cfg.ha_token:
        return CasaHASaida(configurado=True, url=cfg.ha_url, origem="env")
    return CasaHASaida(configurado=False)


@roteador_casa.put("/ha", response_model=CasaHASaida)
def gravar_ha(
    entrada: CasaHAEntrada,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
    fabrica: Callable[[str, str], ClienteHA] = Depends(obter_fabrica_ha),
) -> CasaHASaida:
    """Testa o endereço e a chave; só grava se o Home Assistant responder."""
    url = entrada.url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ErroApi(400, "REQUISICAO_INVALIDA", "O endereço deve começar com http:// ou https://.",
                      [{"campo": "url", "problema": "sem http://"}])
    cliente = fabrica(url, entrada.token.strip())
    try:
        cliente.verificar()
        estados = cliente.listar_estados()
    except ErroHomeAssistant as e:
        raise _erro_ha(e) from e
    c = _config(sessao, usuario.id)
    c.ha_url, c.ha_token = url, entrada.token.strip()
    c.atualizado_em = datetime.now(timezone.utc)
    sessao.commit()
    ambiente.ha = cliente  # passa a valer na hora, sem reiniciar o servidor
    n = sum(1 for e in estados if e.get("entity_id", "").split(".")[0] in DOMINIOS)
    return CasaHASaida(configurado=True, url=url, origem="app", aparelhos_encontrados=n)


# ---------- aparelhos ----------

@roteador_casa.get("/aparelhos", response_model=RespostaAparelhos)
def listar_aparelhos(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> RespostaAparelhos:
    ha = _exigir_ha(ambiente)
    try:
        estados = ha.listar_estados()
    except ErroHomeAssistant as e:
        raise _erro_ha(e) from e
    aparelhos = []
    for e in estados:
        eid = e.get("entity_id", "")
        tipo = DOMINIOS.get(eid.split(".")[0])
        if tipo is None:
            continue
        nome = (e.get("attributes") or {}).get("friendly_name") or eid
        aparelhos.append(AparelhoHA(entity_id=eid, nome=nome, tipo=tipo,
                                    disponivel=e.get("state") != "unavailable"))
    aparelhos.sort(key=lambda a: (a.tipo, a.nome.lower()))
    ativos = repositorio.dispositivos_ativos(sessao, usuario.id)
    escolhidos = {t: (ativos[t].entity_id if t in ativos else None) for t in ("LUZ", "AR", "VOZ")}
    return RespostaAparelhos(aparelhos=aparelhos, escolhidos=escolhidos)


@roteador_casa.put("/aparelhos", response_model=RespostaAparelhos)
def escolher_aparelhos(
    entrada: EscolhaAparelhos,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> RespostaAparelhos:
    """Grava a luminária, o ar e a Alexa escolhidos (None = não usar aquele tipo)."""
    escolha = entrada.model_dump()
    for tipo, eid in escolha.items():
        if eid is not None and not eid.startswith(PREFIXOS[tipo]):
            raise ErroApi(422, "APARELHO_INCOMPATIVEL",
                          f"O aparelho escolhido para {tipo} deve começar com {PREFIXOS[tipo]}",
                          [{"campo": tipo, "problema": eid}])
    if repositorio.episodio_aberto(sessao, usuario.id) is not None:
        raise ErroApi(409, "EPISODIO_EM_ANDAMENTO",
                      "Desfaça os ajustes da casa antes de trocar os aparelhos.")
    repositorio.sincronizar_dispositivos(sessao, usuario.id, escolha)
    c = _config(sessao, usuario.id)
    c.aparelhos_pelo_app = True
    c.atualizado_em = datetime.now(timezone.utc)
    sessao.commit()
    ativos = repositorio.dispositivos_ativos(sessao, usuario.id)
    return RespostaAparelhos(
        aparelhos=[],
        escolhidos={t: (ativos[t].entity_id if t in ativos else None) for t in ("LUZ", "AR", "VOZ")},
    )


@roteador_casa.post("/aparelhos/testar", response_model=TesteAparelhoSaida)
def testar_aparelho(
    entrada: TesteAparelhoEntrada,
    ambiente: Ambiente = Depends(obter_ambiente),
) -> TesteAparelhoSaida:
    """Luminária: apaga e acende (ou acende e apaga), voltando a como estava.
    Alexa: fala uma frase.
    Ar: desligado → liga só a ventilação e desliga de novo; ligado → muda 1 °C e volta.
    O aparelho apita a cada comando. Leva cerca de 15 s por causa da nuvem da LG."""
    ha = _exigir_ha(ambiente)
    if not entrada.entity_id.startswith(PREFIXOS[entrada.tipo]):
        raise ErroApi(422, "APARELHO_INCOMPATIVEL", "Esse aparelho não é do tipo indicado.")
    eid = entrada.entity_id
    try:
        if entrada.tipo == "LUZ":
            luz = AtuadorLuz(ha, eid)
            antes = luz.capturar_estado()
            if antes.get("state") == "on":
                ha.chamar_servico("light", "turn_off", {"entity_id": eid})
                time.sleep(PAUSA_TESTE_LUZ_S)
                luz.restaurar(antes)  # volta com o mesmo brilho e cor
                texto = "A luminária apagou e acendeu de novo."
            else:
                ha.chamar_servico("light", "turn_on", {"entity_id": eid})
                time.sleep(PAUSA_TESTE_LUZ_S)
                ha.chamar_servico("light", "turn_off", {"entity_id": eid})
                texto = "A luminária acendeu e apagou de novo."
            return TesteAparelhoSaida(ok=True, mensagem=texto)
        if entrada.tipo == "VOZ":
            ha.chamar_servico("notify", "send_message", {"entity_id": eid, "message": FRASE_TESTE_VOZ})
            return TesteAparelhoSaida(ok=True, mensagem="A Alexa deve falar agora.")
        ar = AtuadorArCondicionado(ha, eid)
        antes = ar.capturar_estado()
        if antes.get("state") == "off":
            ha.chamar_servico("climate", "set_hvac_mode", {"entity_id": eid, "hvac_mode": "fan_only"})
            time.sleep(PAUSA_TESTE_AR_S)
            ar.restaurar(antes)
            return TesteAparelhoSaida(ok=True, mensagem="O ar ligou a ventilação e desligou de novo.")
        temp = antes.get("temperature")
        if temp is None:
            return TesteAparelhoSaida(ok=True, mensagem="Ar encontrado e ligado (sem temperatura para testar).")
        nova = float(temp) + 1 if float(temp) < 30 else float(temp) - 1
        ha.chamar_servico("climate", "set_temperature", {"entity_id": eid, "temperature": nova})
        time.sleep(PAUSA_TESTE_AR_S)
        ar.restaurar(antes)
        return TesteAparelhoSaida(ok=True, mensagem=f"O ar foi para {nova:g} °C e voltou para {float(temp):g} °C.")
    except ErroHomeAssistant as e:
        return TesteAparelhoSaida(ok=False, mensagem=f"Não respondeu: {e}.")


# ---------- página do computador ----------
# A página /pareamento (código de 6 dígitos, QR e situação da casa) foi para rotas_rede.py
# (etapa 10). LOCAIS continua aqui porque outras rotas "só no computador" usam.

LOCAIS = {"127.0.0.1", "::1", "localhost", "testclient"}
