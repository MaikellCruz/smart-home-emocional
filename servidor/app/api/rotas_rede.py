"""Etapa 10: conexão fácil, troca de rede e modo offline.

Sem token:
- GET  /v1/servidor                identidade do servidor (o app confere depois de achar na rede)
- POST /v1/pareamento/codigo       troca o código de 6 dígitos pelo acesso
- GET  /v1/casa/ha/retorno         volta do login do Home Assistant (navegador do celular)
- GET  /                           página do app (client_id do login do Home Assistant)
Só no próprio computador:
- GET  /pareamento                 página com o código, o QR e a situação da casa
- GET  /v1/pareamento/atual        código em vigor (a página atualiza sozinha)
- GET  /v1/situacao                situação da rede e da casa (para a página)
Com token:
- GET  /v1/casa/ha/procurar        Home Assistants anunciados na rede
- POST /v1/casa/ha/entrar          endereço de login do Home Assistant
- POST /v1/casa/ha/reencontrar     procura de novo o Home Assistant salvo (IP mudou)
- GET  /v1/casa/situacao           Home Assistant e aparelhos respondem?
- GET  /v1/offline/pacote          regras, calibração e estado para o celular avaliar sozinho
- POST /v1/offline/itens           o que o celular registrou sem servidor
"""

from __future__ import annotations

import html
import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.erros import ErroApi
from app.api.esquemas import (
    AparelhoSituacao,
    CodigoAtual,
    EntrarHAEntrada,
    EntrarHASaida,
    HAEncontradoSaida,
    LoteItensCelular,
    PacoteOffline,
    ParearEntrada,
    ParearSaida,
    ReencontrarHASaida,
    RespostaItensCelular,
    RespostaProcurarHA,
    ServidorInfo,
    SituacaoCasa,
)
from app.api.rotas import usuario_atual
from app.api.rotas_casa import LOCAIS, obter_fabrica_ha
from app.api.seguranca import exigir_token
from app.atuadores.erros import ErroHomeAssistant
from app.atuadores.interface import ClienteHA
from app.config import obter_config
from app.persistencia import contas, repositorio
from app.persistencia.banco import obter_sessao
from app.persistencia.modelos import (
    ConfigCasa,
    Dispositivo,
    EstadoAtual,
    SessaoApp,
    Usuario,
)
from app.rede import identidade
from app.rede.descoberta_ha import ProcuradorHA, ProcuradorZeroconf
from app.rede.ha_login import ErroLoginHA, TrocaHA, TrocaHAReal, pedidos_login
from app.rede.pareamento import CodigoPareamento, codigo_do_servidor
from app.rede.vigia import lembrar_uuid, reencontrar_ha
from app.servicos.ambiente import Ambiente, obter_ambiente

roteador_rede = APIRouter()
roteador_rede_auth = APIRouter(dependencies=[Depends(exigir_token)])

NOMES = {"LUZ": "Luminária", "AR": "Ar-condicionado", "VOZ": "Alexa"}


# ---------- dependências (os testes trocam) ----------

def obter_procurador_ha() -> ProcuradorHA:
    return ProcuradorZeroconf()


def obter_troca_ha() -> TrocaHA:
    return TrocaHAReal(obter_config().ha_timeout_s)


def obter_codigo() -> CodigoPareamento:
    return codigo_do_servidor


def _so_local(request: Request) -> None:
    if request.client is None or request.client.host not in LOCAIS:
        raise ErroApi(403, "SO_NO_SERVIDOR", "Abra esta página no próprio computador do servidor.")


# ---------- identidade e pareamento ----------

@roteador_rede.get("/v1/servidor", response_model=ServidorInfo)
def servidor(sessao: Session = Depends(obter_sessao)) -> ServidorInfo:
    return ServidorInfo(servidor_id=identidade.servidor_id(sessao),
                        nome=identidade.nome_do_computador(),
                        tem_conta=contas.existe_conta(sessao))


@roteador_rede.post("/v1/pareamento/codigo", response_model=ParearSaida)
def parear(
    entrada: ParearEntrada,
    sessao: Session = Depends(obter_sessao),
    codigo: CodigoPareamento = Depends(obter_codigo),
) -> ParearSaida:
    if codigo.parado():
        raise ErroApi(429, "MUITAS_TENTATIVAS",
                      "Muitos códigos errados. Espere um minuto e use o código novo da tela.")
    if not codigo.conferir(entrada.codigo):
        raise ErroApi(422, "CODIGO_INVALIDO",
                      "Código errado ou vencido. Confira o código que aparece no computador.")
    tem_conta = contas.existe_conta(sessao)
    return ParearSaida(servidor_id=identidade.servidor_id(sessao),
                       nome=identidade.nome_do_computador(), tem_conta=tem_conta,
                       token=None if tem_conta else obter_config().api_token)


@roteador_rede.get("/v1/pareamento/atual", response_model=CodigoAtual, include_in_schema=False)
def codigo_atual(request: Request, codigo: CodigoPareamento = Depends(obter_codigo)) -> CodigoAtual:
    _so_local(request)
    valor, expira = codigo.atual()
    segundos = max(0, int((expira - datetime.now(timezone.utc)).total_seconds()))
    return CodigoAtual(codigo=valor, expira_em=expira, segundos=segundos, parado=codigo.parado())


# ---------- Home Assistant: procurar, entrar, reencontrar ----------

def _url_em_uso(sessao: Session, usuario_id: int) -> str | None:
    c = sessao.get(ConfigCasa, usuario_id)
    return c.ha_url if c and c.ha_url else obter_config().ha_url


@roteador_rede_auth.get("/v1/casa/ha/procurar", response_model=RespostaProcurarHA)
def procurar_ha(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    procurador: ProcuradorHA = Depends(obter_procurador_ha),
) -> RespostaProcurarHA:
    em_uso = (_url_em_uso(sessao, usuario.id) or "").rstrip("/")
    achados = procurador.procurar()
    return RespostaProcurarHA(encontrados=[
        HAEncontradoSaida(nome=a.nome, url=a.url, versao=a.versao, uuid=a.uuid,
                          em_uso=a.url.rstrip("/") == em_uso)
        for a in achados])


@roteador_rede_auth.post("/v1/casa/ha/entrar", response_model=EntrarHASaida)
def entrar_ha(entrada: EntrarHAEntrada, request: Request) -> EntrarHASaida:
    url = entrada.url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ErroApi(400, "REQUISICAO_INVALIDA", "O endereço deve começar com http:// ou https://.",
                      [{"campo": "url", "problema": "sem http://"}])
    # o endereço do servidor como o celular o vê: o navegador volta para ele depois do login
    base = str(request.base_url).rstrip("/")
    return EntrarHASaida(endereco=pedidos_login.iniciar(url, base))


@roteador_rede.get("/v1/casa/ha/retorno", response_class=HTMLResponse, include_in_schema=False)
def retorno_ha(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    sessao: Session = Depends(obter_sessao),
    ambiente: Ambiente = Depends(obter_ambiente),
    troca: TrocaHA = Depends(obter_troca_ha),
    fabrica: Callable[[str, str], ClienteHA] = Depends(obter_fabrica_ha),
    procurador: ProcuradorHA = Depends(obter_procurador_ha),
) -> HTMLResponse:
    """O navegador do celular chega aqui depois do login no Home Assistant."""
    pedido = pedidos_login.consumir(state or "")
    if error or not code or pedido is None:
        return _pagina_retorno(False, "O login não foi concluído (cancelado ou demorou demais). "
                                      "Volte ao app e tente de novo.", 400)
    try:
        chave = troca.obter_chave(pedido.ha_url, code, pedido.client_id)
        cliente = fabrica(pedido.ha_url, chave)
        cliente.verificar()
    except (ErroLoginHA, ErroHomeAssistant) as e:
        return _pagina_retorno(False, f"Não deu certo: {e}. Volte ao app e tente de novo.", 502)
    usuario = sessao.scalars(select(Usuario).order_by(Usuario.id)).first()
    c = sessao.get(ConfigCasa, usuario.id)
    if c is None:
        c = ConfigCasa(usuario_id=usuario.id, aparelhos_pelo_app=False)
        sessao.add(c)
    c.ha_url, c.ha_token = pedido.ha_url, chave
    c.atualizado_em = datetime.now(timezone.utc)
    try:
        lembrar_uuid(sessao, pedido.ha_url, procurador.procurar(1.5))
    except Exception:  # noqa: BLE001 - o uuid é só para reencontrar depois
        pass
    sessao.commit()
    ambiente.ha = cliente
    return _pagina_retorno(True, "Pronto! O Home Assistant está conectado. Volte ao app.")


def _pagina_retorno(ok: bool, texto: str, status: int = 200) -> HTMLResponse:
    titulo = "Casa conectada" if ok else "Não foi possível conectar"
    pagina = PAGINA_RETORNO.replace("__TITULO__", titulo).replace("__TEXTO__", html.escape(texto))
    return HTMLResponse(pagina, status_code=status)


@roteador_rede_auth.post("/v1/casa/ha/reencontrar", response_model=ReencontrarHASaida)
def reencontrar(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
    procurador: ProcuradorHA = Depends(obter_procurador_ha),
    fabrica: Callable[[str, str], ClienteHA] = Depends(obter_fabrica_ha),
) -> ReencontrarHASaida:
    if ambiente.ha is not None:
        try:
            ambiente.ha.verificar()
            return ReencontrarHASaida(ok=True, url=_url_em_uso(sessao, usuario.id),
                                      mensagem="O Home Assistant está respondendo.")
        except ErroHomeAssistant:
            pass
    achado = reencontrar_ha(sessao, usuario.id, procurador, fabrica)
    if achado is None:
        return ReencontrarHASaida(ok=False, mensagem=(
            "Não achei o Home Assistant nesta rede. Ele está ligado e na mesma rede do computador?"))
    sessao.commit()
    ambiente.ha = achado[1]
    return ReencontrarHASaida(ok=True, url=achado[0],
                              mensagem=f"Home Assistant reencontrado em {achado[0]}.")


def _situacao(sessao: Session, usuario_id: int, ambiente: Ambiente) -> SituacaoCasa:
    c = sessao.get(ConfigCasa, usuario_id)
    ha_ok = False
    if ambiente.ha is not None:
        try:
            ambiente.ha.verificar()
            ha_ok = True
        except ErroHomeAssistant:
            ha_ok = False
    aparelhos = []
    for d in sessao.scalars(select(Dispositivo).where(Dispositivo.usuario_id == usuario_id,
                                                      Dispositivo.ativo.is_(True))
                            .order_by(Dispositivo.tipo)):
        if not d.entity_id:
            continue
        ok, detalhe = False, "sem Home Assistant"
        if ha_ok:
            try:
                ambiente.ha.obter_estado(d.entity_id)
                ok, detalhe = True, None
            except ErroHomeAssistant as e:
                detalhe = str(e)
        aparelhos.append(AparelhoSituacao(tipo=d.tipo, nome=NOMES.get(d.tipo, d.tipo), ok=ok,
                                          detalhe=detalhe))
    return SituacaoCasa(
        servidor_nome=identidade.nome_do_computador(), servidor_ip=identidade.ip_da_rede(),
        ha_configurado=ambiente.ha is not None, ha_ok=ha_ok,
        ha_url=(c.ha_url if c and c.ha_url else obter_config().ha_url),
        aparelhos=aparelhos)


@roteador_rede_auth.get("/v1/casa/situacao", response_model=SituacaoCasa)
def situacao_casa(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> SituacaoCasa:
    return _situacao(sessao, usuario.id, ambiente)


@roteador_rede.get("/v1/situacao", include_in_schema=False)
def situacao_local(
    request: Request,
    sessao: Session = Depends(obter_sessao),
    ambiente: Ambiente = Depends(obter_ambiente),
) -> dict:
    """Para a página do computador (sem token, mas só no próprio computador)."""
    _so_local(request)
    usuario = sessao.scalars(select(Usuario).order_by(Usuario.id)).first()
    s = _situacao(sessao, usuario.id, ambiente).model_dump()
    celulares = sessao.scalars(
        select(SessaoApp).where(SessaoApp.encerrada.is_(False))
        .order_by(SessaoApp.ultimo_uso.desc()).limit(5))
    s["celulares"] = [{"aparelho": x.aparelho or "Celular", "ultimo_uso": x.ultimo_uso.isoformat()}
                      for x in celulares]
    s["tem_conta"] = contas.existe_conta(sessao)
    return s


# ---------- modo offline ----------

@roteador_rede_auth.get("/v1/offline/pacote", response_model=PacoteOffline)
def pacote_offline(
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> PacoteOffline:
    base = repositorio.linha_base_vigente(sessao, usuario.id)
    e = sessao.get(EstadoAtual, usuario.id)
    h = repositorio.obter_silencio(sessao, usuario.id)
    return PacoteOffline(
        regras=asdict(repositorio.obter_regras(sessao, usuario.id)),
        calibrado=base is not None,
        mu=base.mu if base else None, sigma=base.sigma if base else None,
        linha_base_desde=base.vigente_desde if base else None,
        estado=e.estado, seq_subida=e.seq_subida, seq_descida=e.seq_descida,
        ultima_mudanca=e.ultima_mudanca, ultima_notificacao=e.ultima_notificacao,
        ultima_janela=repositorio.ultima_janela_avaliada(sessao, usuario.id),
        tipo_som=repositorio.obter_preferencias(sessao, usuario.id).tipo_som,
        silencio_ativo=h.ativo, silencio_inicio=h.inicio.strftime("%H:%M"),
        silencio_fim=h.fim.strftime("%H:%M"),
        gerado_em=datetime.now(timezone.utc),
    )


@roteador_rede_auth.post("/v1/offline/itens", response_model=RespostaItensCelular)
def receber_itens(
    lote: LoteItensCelular,
    sessao: Session = Depends(obter_sessao),
    usuario: Usuario = Depends(usuario_atual),
) -> RespostaItensCelular:
    agora = datetime.now(timezone.utc)
    limite = agora.timestamp() + obter_config().tolerancia_futuro_min * 60
    futuros = [i for i, it in enumerate(lote.itens) if it.momento.timestamp() > limite]
    if futuros:
        raise ErroApi(400, "MOMENTO_NO_FUTURO", "Há itens com horário no futuro.",
                      [{"campo": f"itens.{i}.momento", "problema": "horário no futuro"}
                       for i in futuros])
    gravados, repetidos = repositorio.gravar_itens_do_celular(
        sessao, usuario.id,
        [(it.id_local, it.tipo, it.momento, it.dados) for it in lote.itens], agora)
    sessao.commit()
    return RespostaItensCelular(gravados=gravados, repetidos=repetidos)


# ---------- páginas ----------

@roteador_rede.get("/", response_class=HTMLResponse, include_in_schema=False)
def pagina_app(request: Request) -> HTMLResponse:
    """Identificação do app para o login do Home Assistant (client_id = este endereço)."""
    base = str(request.base_url).rstrip("/")
    return HTMLResponse(PAGINA_APP.replace("__RETORNO__", html.escape(base + "/v1/casa/ha/retorno")))


@roteador_rede.get("/pareamento", response_class=HTMLResponse, include_in_schema=False)
def pagina_pareamento(request: Request, sessao: Session = Depends(obter_sessao)) -> HTMLResponse:
    _so_local(request)
    porta = request.url.port or obter_config().porta
    endereco = f"http://{identidade.ip_da_rede()}:{porta}"
    tem_conta = contas.existe_conta(sessao)
    qr = json.dumps({"servidor": endereco, "token": "" if tem_conta else obter_config().api_token,
                     "id": identidade.servidor_id(sessao)})
    pagina = (PAGINA_PAREAMENTO
              .replace("__QR__", json.dumps(qr))
              .replace("__ENDERECO__", html.escape(endereco))
              .replace("__NOME__", html.escape(identidade.nome_do_computador())))
    return HTMLResponse(pagina)


PAGINA_APP = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Smart Home Emocional</title><link rel="redirect_uri" href="__RETORNO__"></head>
<body style="font-family:system-ui;background:#F6F4EF;color:#18211F;padding:40px">
<h1>Smart Home Emocional</h1><p>Servidor da casa. Use o aplicativo no celular.</p></body></html>"""

PAGINA_RETORNO = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITULO__</title>
<style>body{margin:0;font-family:system-ui,sans-serif;background:#F6F4EF;color:#18211F;
display:flex;min-height:100vh;align-items:center;justify-content:center;padding:24px;box-sizing:border-box}
main{background:#fff;border:1px solid #E6E2D9;border-radius:24px;padding:28px;max-width:380px;text-align:center}
h1{font-size:24px;margin:0 0 10px}p{color:#3B4744;line-height:1.5}
a{display:block;margin-top:18px;background:#1F6F65;color:#fff;text-decoration:none;font-weight:600;
padding:15px;border-radius:16px}</style></head><body><main>
<h1>__TITULO__</h1><p>__TEXTO__</p>
<a href="smarthomeemocional://ha-conectado">Voltar ao app</a></main></body></html>"""

PAGINA_PAREAMENTO = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Conectar o app — Smart Home Emocional</title>
<script src="https://cdn.jsdelivr.net/npm/qrcode-generator@1.4.4/qrcode.js"></script>
<style>
*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,sans-serif;background:#F6F4EF;color:#18211F}
main{max-width:1000px;margin:0 auto;padding:36px 40px;display:grid;grid-template-columns:1fr 280px;gap:32px}
.marca{display:flex;align-items:center;gap:10px;font-weight:700;font-size:16px}
.logo{width:36px;height:36px;border-radius:10px;background:#1F6F65}
.selo{display:inline-flex;gap:6px;align-items:center;background:#DCEDE9;color:#1F6F65;font-size:13px;
font-weight:600;padding:6px 12px;border-radius:99px;margin-top:16px}
.selo i{width:8px;height:8px;border-radius:4px;background:#1F6F65}
h1{font-size:30px;line-height:1.15;margin:18px 0}
.codigo{display:flex;gap:8px;align-items:center}
.codigo span{width:64px;height:80px;border-radius:14px;background:#fff;border:1px solid #E6E2D9;display:flex;
align-items:center;justify-content:center;font-weight:800;font-size:40px}
.codigo b{width:14px}
.fraco{color:#5F6B68;font-size:14px}
.cartao{background:#fff;border:1px solid #E6E2D9;border-radius:18px;padding:18px;margin-bottom:14px}
.cartao h2{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#5F6B68;margin:0 0 10px}
.linha{display:flex;justify-content:space-between;font-size:14px;padding:4px 0;gap:8px}
.ok{color:#1F6F65;font-weight:600}.ruim{color:#8A2E22;font-weight:600}
#qr svg{width:180px;height:180px;display:block;margin:0 auto}
</style></head><body><main>
<section>
  <div class="marca"><span class="logo"></span>Smart Home Emocional</div>
  <span class="selo"><i></i>Servidor ligado · __NOME__</span>
  <h1>Conectar o app: digite este código no celular</h1>
  <div class="codigo" id="codigo" aria-live="polite"></div>
  <p class="fraco" id="validade">&nbsp;</p>
  <p class="fraco">O app acha este computador sozinho se os dois estiverem no mesmo Wi-Fi.
  Endereço: <code>__ENDERECO__</code></p>
  <div class="cartao" style="margin-top:24px"><h2>Situação da casa</h2><div id="situacao" class="fraco">Carregando…</div></div>
</section>
<aside>
  <div class="cartao"><div id="qr" aria-label="Código QR com o endereço do servidor"></div>
  <p class="fraco" style="text-align:center;margin:10px 0 0">Ou leia este QR com o app</p></div>
  <div class="cartao"><h2>Celulares conectados</h2><div id="celulares" class="fraco">—</div></div>
</aside>
</main>
<script>
try { var q = qrcode(0, 'M'); q.addData(__QR__); q.make();
  document.getElementById('qr').innerHTML = q.createSvgTag(5, 6); } catch (e) {}
function esc(t){return String(t).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
async function codigo(){
  try{const r=await fetch('/v1/pareamento/atual');const d=await r.json();
    const c=d.codigo.split('');
    document.getElementById('codigo').innerHTML=c.map(function(x,i){return (i==3?'<b></b>':'')+'<span>'+x+'</span>';}).join('');
    const m=Math.floor(d.segundos/60), s=String(d.segundos%60).padStart(2,'0');
    document.getElementById('validade').textContent=d.parado?'Muitos códigos errados: aguarde um minuto.'
      :'Novo código em '+m+':'+s+' · vale para um celular';
  }catch(e){}
}
async function situacao(){
  try{const r=await fetch('/v1/situacao');const d=await r.json();
    let h='<div class="linha"><span>Rede deste computador</span><span>'+esc(d.servidor_ip)+'</span></div>';
    h+='<div class="linha"><span>Home Assistant</span><span class="'+(d.ha_ok?'ok':'ruim')+'">'
      +(d.ha_configurado?(d.ha_ok?'respondendo':'sem resposta'):'não configurado')+'</span></div>';
    d.aparelhos.forEach(function(a){h+='<div class="linha"><span>'+esc(a.nome)+'</span><span class="'+(a.ok?'ok':'ruim')+'">'
      +(a.ok?'respondendo':'sem resposta')+'</span></div>';});
    if(d.ha_configurado&&!d.ha_ok) h+='<p>Trocou de rede? O servidor procura o Home Assistant sozinho a cada minuto.</p>';
    document.getElementById('situacao').innerHTML=h;
    document.getElementById('celulares').innerHTML=d.celulares.length?d.celulares.map(function(c){
      return '<div class="linha"><span>'+esc(c.aparelho)+'</span><span>'+new Date(c.ultimo_uso).toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'})+'</span></div>';}).join('')
      :(d.tem_conta?'Nenhum celular conectado.':'Nenhum ainda: digite o código no app.');
  }catch(e){}
}
codigo();situacao();setInterval(codigo,1000);setInterval(situacao,10000);
</script></body></html>"""
