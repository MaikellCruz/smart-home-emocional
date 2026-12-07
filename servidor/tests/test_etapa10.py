"""Etapa 10: código de 6 dígitos, Home Assistant (procurar, entrar, reencontrar), situação,
pacote e itens do modo offline, e a casa sem agir por amostras atrasadas."""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest

from app.api.rotas_casa import obter_fabrica_ha
from app.api.rotas_rede import obter_codigo, obter_procurador_ha, obter_troca_ha
from app.config import obter_config
from app.main import app
from app.persistencia.banco import SessaoLocal
from app.rede import identidade
from app.rede.descoberta_ha import HAEncontrado, montar_url
from app.rede.pareamento import MAX_ERROS, CodigoPareamento
from tests.ajudantes import enviar
from tests.fakes import HASimulado

CONTA = {"nome": "Maikell", "email": "maikell@exemplo.com", "senha": "senha1234"}
URL_A = "http://192.168.3.98"
URL_B = "http://192.168.43.57:8123"


class Relogio:
    def __init__(self):
        self.t = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t


class ProcuradorFalso:
    def __init__(self, achados=None):
        self.achados = achados or []

    def procurar(self, tempo_s=3.0):
        return list(self.achados)


class TrocaFalsa:
    def __init__(self):
        self.pedidos = []

    def obter_chave(self, ha_url, codigo, client_id):
        self.pedidos.append((ha_url, codigo, client_id))
        return "chave-longa-do-ha"


@pytest.fixture
def codigo_fixo():
    # primeiro código conhecido; depois de usado, o servidor gera outro (diferente)
    seq = iter(["482913"] + [f"{n:06d}" for n in range(100, 200)])
    c = CodigoPareamento(gerar=lambda: next(seq))
    app.dependency_overrides[obter_codigo] = lambda: c
    yield c
    app.dependency_overrides.pop(obter_codigo, None)


@pytest.fixture
def rede():
    """Dois Home Assistants simulados (endereço antigo e novo) e um procurador falso."""
    has = {URL_A: HASimulado(), URL_B: HASimulado()}
    procurador = ProcuradorFalso()
    troca = TrocaFalsa()
    app.dependency_overrides[obter_fabrica_ha] = lambda: (lambda url, token: has[url.rstrip("/")])
    app.dependency_overrides[obter_procurador_ha] = lambda: procurador
    app.dependency_overrides[obter_troca_ha] = lambda: troca
    yield has, procurador, troca
    for dep in (obter_fabrica_ha, obter_procurador_ha, obter_troca_ha):
        app.dependency_overrides.pop(dep, None)


# ---------- código de 6 dígitos ----------

def test_codigo_sem_ter_sido_mostrado_nao_vale():
    c = CodigoPareamento(gerar=lambda: "482913")
    assert c.conferir("482913") is False  # ninguém viu o código ainda


def test_codigo_vale_uma_vez_e_vence():
    r = Relogio()
    seq = iter(["111111", "222222", "333333", "444444"])
    c = CodigoPareamento(relogio=r, gerar=lambda: next(seq))
    assert c.atual()[0] == "111111"
    assert c.conferir("111 111") is True
    assert c.conferir("111111") is False  # uso único: já trocou
    assert c.atual()[0] == "222222"  # o acerto já trocou o código; o erro não troca
    r.t += timedelta(minutes=6)
    assert c.conferir("222222") is False  # venceu


def test_muitos_erros_param_o_pareamento():
    r = Relogio()
    c = CodigoPareamento(relogio=r, gerar=lambda: "123456")
    c.atual()
    for _ in range(MAX_ERROS):
        assert c.conferir("000000") is False
    assert c.parado()
    assert c.conferir("123456") is False
    r.t += timedelta(minutes=2)
    assert not c.parado()
    assert c.conferir("123456") is True


def test_parear_sem_conta_devolve_o_codigo_de_acesso(cliente, codigo_fixo):
    codigo_fixo.atual()  # a página do computador mostra o código
    info = cliente.get("/v1/servidor").json()
    assert len(info["servidor_id"]) == 32 and info["tem_conta"] is False
    r = cliente.post("/v1/pareamento/codigo", json={"codigo": "482 913", "aparelho": "Galaxy"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["servidor_id"] == info["servidor_id"] and d["token"] == obter_config().api_token
    # o mesmo código não serve de novo
    r = cliente.post("/v1/pareamento/codigo", json={"codigo": "482913"})
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "CODIGO_INVALIDO"


def test_parear_com_conta_nao_entrega_o_codigo_de_acesso(cliente, cab, codigo_fixo):
    assert cliente.post("/v1/conta/criar", json=CONTA, headers=cab).status_code == 201
    codigo_fixo.atual()
    r = cliente.post("/v1/pareamento/codigo", json={"codigo": "482913"})
    assert r.status_code == 200 and r.json()["tem_conta"] is True and r.json()["token"] is None


def test_identidade_nao_muda(cliente):
    a = cliente.get("/v1/servidor").json()["servidor_id"]
    b = cliente.get("/v1/servidor").json()["servidor_id"]
    assert a == b


def test_codigo_atual_e_pagina_no_proprio_computador(cliente):
    d = cliente.get("/v1/pareamento/atual").json()
    assert len(d["codigo"]) == 6 and d["codigo"].isdigit() and 0 < d["segundos"] <= 300
    p = cliente.get("/pareamento")
    assert p.status_code == 200 and "Conectar o app" in p.text and "/v1/pareamento/atual" in p.text
    s = cliente.get("/v1/situacao")
    assert s.status_code == 200 and "celulares" in s.json()


# ---------- Home Assistant ----------

def test_procurar_marca_o_que_esta_em_uso(cliente, cab, rede):
    _, procurador, _ = rede
    procurador.achados = [HAEncontrado("u1", "Casa", URL_A, "2026.11", "192.168.3.98")]
    assert cliente.put("/v1/casa/ha", json={"url": URL_A, "token": "t" * 20},
                       headers=cab).status_code == 200
    d = cliente.get("/v1/casa/ha/procurar", headers=cab).json()["encontrados"]
    assert d == [{"nome": "Casa", "url": URL_A, "versao": "2026.11", "uuid": "u1", "em_uso": True}]


def test_entrar_com_o_home_assistant(cliente, cab, rede):
    has, procurador, troca = rede
    procurador.achados = [HAEncontrado("u1", "Casa", URL_A, "2026.11", "192.168.3.98")]
    r = cliente.post("/v1/casa/ha/entrar", json={"url": URL_A + "/"}, headers=cab)
    assert r.status_code == 200, r.text
    endereco = urlparse(r.json()["endereco"])
    q = parse_qs(endereco.query)
    assert endereco.path == "/auth/authorize" and endereco.netloc == "192.168.3.98"
    assert q["client_id"] == ["http://testserver/"]
    assert q["redirect_uri"] == ["http://testserver/v1/casa/ha/retorno"]

    volta = cliente.get("/v1/casa/ha/retorno", params={"code": "abc", "state": q["state"][0]})
    assert volta.status_code == 200 and "Casa conectada" in volta.text
    assert troca.pedidos == [(URL_A, "abc", "http://testserver/")]
    assert cliente.get("/v1/casa/ha", headers=cab).json()["url"] == URL_A
    with SessaoLocal() as s:
        assert identidade.ler(s, identidade.HA_UUID) == "u1"
    # o state é de uso único
    de_novo = cliente.get("/v1/casa/ha/retorno", params={"code": "abc", "state": q["state"][0]})
    assert de_novo.status_code == 400


def test_retorno_cancelado(cliente, rede):
    r = cliente.get("/v1/casa/ha/retorno", params={"error": "access_denied", "state": "x"})
    assert r.status_code == 400 and "não foi concluído" in r.text


def test_reencontra_o_home_assistant_quando_o_ip_muda(cliente, cab, rede, ambiente):
    has, procurador, _ = rede
    assert cliente.put("/v1/casa/ha", json={"url": URL_A, "token": "t" * 20},
                       headers=cab).status_code == 200
    with SessaoLocal() as s:
        identidade.gravar(s, identidade.HA_UUID, "u1")
        s.commit()
    has[URL_A].falhar.add("api")  # trocou de rede: o endereço antigo não responde
    procurador.achados = [HAEncontrado("outro", "Vizinho", "http://192.168.43.9:8123", "", "192.168.43.9"),
                          HAEncontrado("u1", "Casa", URL_B, "2026.11", "192.168.43.57")]
    r = cliente.post("/v1/casa/ha/reencontrar", headers=cab).json()
    assert r["ok"] is True and r["url"] == URL_B
    assert cliente.get("/v1/casa/ha", headers=cab).json()["url"] == URL_B
    assert ambiente.ha is has[URL_B]


def test_nao_troca_para_outro_home_assistant(cliente, cab, rede):
    has, procurador, _ = rede
    cliente.put("/v1/casa/ha", json={"url": URL_A, "token": "t" * 20}, headers=cab)
    with SessaoLocal() as s:
        identidade.gravar(s, identidade.HA_UUID, "u1")
        s.commit()
    has[URL_A].falhar.add("api")
    procurador.achados = [HAEncontrado("outro", "Vizinho", URL_B, "", "192.168.43.57")]
    r = cliente.post("/v1/casa/ha/reencontrar", headers=cab).json()
    assert r["ok"] is False
    assert cliente.get("/v1/casa/ha", headers=cab).json()["url"] == URL_A


def test_situacao_da_casa(cliente, cab):
    d = cliente.get("/v1/casa/situacao", headers=cab).json()
    assert d["ha_ok"] is True
    assert {(a["tipo"], a["ok"]) for a in d["aparelhos"]} == {("AR", True), ("LUZ", True)}


def test_montar_url():
    assert montar_url("192.168.0.5", 80) == "http://192.168.0.5"
    assert montar_url("192.168.0.5", 8123) == "http://192.168.0.5:8123"


# ---------- modo offline ----------

def test_pacote_offline(calibrado, cab):
    d = calibrado.get("/v1/offline/pacote", headers=cab).json()
    assert d["calibrado"] is True and abs(d["mu"] - 70) < 0.01
    assert d["regras"]["janela_min"] == 10 and d["estado"] == "NORMAL"
    assert d["ultima_janela"] is not None and d["silencio_ativo"] is False


def test_itens_do_celular_sem_duplicar(com_consentimento, cab):
    c = com_consentimento
    t = datetime.now(timezone.utc) - timedelta(hours=1)
    itens = [
        {"id_local": "a" * 32, "tipo": "EPISODIO", "momento": t.isoformat(),
         "dados": {"estado": "LEVE", "fc": 96, "z": 2.1}},
        {"id_local": "b" * 32, "tipo": "AUTORRELATO",
         "momento": (t + timedelta(minutes=5)).isoformat(), "dados": {"tipo": "ESTRESSADO"}},
        {"id_local": "c" * 32, "tipo": "ACAO",
         "momento": (t + timedelta(minutes=6)).isoformat(), "dados": {"acao": "RESPIRAR"}},
    ]
    r = c.post("/v1/offline/itens", json={"itens": itens}, headers=cab)
    assert r.json() == {"gravados": 3, "repetidos": 0}
    r = c.post("/v1/offline/itens", json={"itens": itens}, headers=cab)
    assert r.json() == {"gravados": 0, "repetidos": 3}
    h = c.get("/v1/historico", headers=cab).json()
    assert [a["tipo"] for a in h["autorrelatos"]] == ["ESTRESSADO"]
    assert [i["tipo"] for i in h["do_celular"]] == ["EPISODIO", "ACAO"]
    assert h["do_celular"][0]["dados"]["estado"] == "LEVE"
    exp = c.get("/v1/dados/exportar", headers=cab).json()
    assert len(exp["do_celular"]) == 3


def test_item_no_futuro_e_recusado(com_consentimento, cab):
    t = datetime.now(timezone.utc) + timedelta(hours=1)
    r = com_consentimento.post("/v1/offline/itens", headers=cab, json={"itens": [
        {"id_local": "d" * 32, "tipo": "ACAO", "momento": t.isoformat(), "dados": {}}]})
    assert r.status_code == 400


def test_amostras_atrasadas_nao_acionam_a_casa(calibrado, cab, ambiente, monkeypatch):
    monkeypatch.setattr(obter_config(), "atraso_max_acao_min", 30)
    d = enviar(calibrado, cab, [(12, 82), (13, 82), (14, 82), (15, 82)])  # 8 h atrás
    assert d["estado"] != "NORMAL"  # o estado é registrado...
    assert d["acoes"] == [] and d["notificacao"]["deve_notificar"] is False  # ...sem agir
    assert ambiente.ha.chamadas == []
