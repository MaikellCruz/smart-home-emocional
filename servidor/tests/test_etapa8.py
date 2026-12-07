"""Etapa 8: assistente de primeira configuração (Home Assistant e aparelhos pelo app)."""

import pytest

import app.api.rotas_casa as rotas_casa
from app.api.rotas_casa import FRASE_TESTE_VOZ, obter_fabrica_ha
from app.main import app
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import ConfigCasa
from tests.ajudantes import enviar
from tests.fakes import estado_ar, estado_luz

HA = {"url": "http://192.168.3.98/", "token": "x" * 40}


@pytest.fixture
def ha_da_casa(ambiente):
    """O Home Assistant simulado já conhece alguns aparelhos; a fábrica devolve ele mesmo."""
    ha = ambiente.ha
    ha.estados["light.luminaria"] = dict(estado_luz(), attributes={
        **estado_luz()["attributes"], "friendly_name": "Luminária"})
    ha.estados["light.sala"] = dict(estado_luz(), attributes={"friendly_name": "Lâmpada da sala"})
    ha.estados["climate.ar"] = dict(estado_ar(temperature=26.0),
                                    attributes={**estado_ar()["attributes"], "temperature": 26.0,
                                                "friendly_name": "Ar"})
    ha.estados["notify.echo_announce"] = {"state": "unknown", "attributes": {"friendly_name": "Echo"}}
    ha.estados["sensor.temperatura"] = {"state": "24", "attributes": {}}
    ha.estados["light.quebrada"] = {"state": "unavailable", "attributes": {}}
    app.dependency_overrides[obter_fabrica_ha] = lambda: (lambda url, token: ha)
    pausa, rotas_casa.PAUSA_TESTE_LUZ_S = rotas_casa.PAUSA_TESTE_LUZ_S, 0
    pausa_ar, rotas_casa.PAUSA_TESTE_AR_S = rotas_casa.PAUSA_TESTE_AR_S, 0
    yield ha
    rotas_casa.PAUSA_TESTE_LUZ_S = pausa
    rotas_casa.PAUSA_TESTE_AR_S = pausa_ar
    app.dependency_overrides.pop(obter_fabrica_ha, None)


# ---------- Home Assistant ----------

def test_gravar_ha_testa_e_guarda(cliente, cab, ha_da_casa):
    r = cliente.put("/v1/casa/ha", json=HA, headers=cab)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["configurado"] and d["origem"] == "app" and d["url"] == "http://192.168.3.98"
    assert d["aparelhos_encontrados"] == 5  # 3 luzes, 1 ar, 1 notify (o sensor não conta)
    assert cliente.get("/v1/casa/ha", headers=cab).json()["origem"] == "app"
    with SessaoLocal() as s:
        c = s.get(ConfigCasa, 1)
        assert c.ha_token == "x" * 40


def test_ha_nunca_devolve_a_chave(cliente, cab, ha_da_casa):
    cliente.put("/v1/casa/ha", json=HA, headers=cab)
    assert "token" not in cliente.get("/v1/casa/ha", headers=cab).json()


def test_ha_inacessivel_nao_grava(cliente, cab, ha_da_casa):
    ha_da_casa.falhar.add("api")
    r = cliente.put("/v1/casa/ha", json=HA, headers=cab)
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "HA_INACESSIVEL"
    with SessaoLocal() as s:
        assert s.get(ConfigCasa, 1) is None


def test_endereco_sem_http(cliente, cab, ha_da_casa):
    r = cliente.put("/v1/casa/ha", json={**HA, "url": "192.168.3.98"}, headers=cab)
    assert r.status_code == 400


def test_rotas_da_casa_exigem_token(cliente):
    assert cliente.get("/v1/casa/ha").status_code == 401
    assert cliente.get("/v1/casa/aparelhos").status_code == 401


# ---------- aparelhos ----------

def test_listar_aparelhos_por_tipo(cliente, cab, ha_da_casa):
    d = cliente.get("/v1/casa/aparelhos", headers=cab).json()
    ids = {a["entity_id"]: a for a in d["aparelhos"]}
    assert "sensor.temperatura" not in ids
    assert ids["light.luminaria"]["tipo"] == "LUZ" and ids["light.luminaria"]["nome"] == "Luminária"
    assert ids["climate.ar"]["tipo"] == "AR" and ids["notify.echo_announce"]["tipo"] == "VOZ"
    assert ids["light.quebrada"]["disponivel"] is False
    # o que está em uso vem do .env dos testes
    assert d["escolhidos"] == {"LUZ": "light.teste", "AR": "climate.teste", "VOZ": None}


def test_escolher_aparelhos(cliente, cab, ha_da_casa):
    r = cliente.put("/v1/casa/aparelhos", headers=cab,
                    json={"LUZ": "light.luminaria", "AR": "climate.ar", "VOZ": None})
    assert r.status_code == 200, r.text
    assert r.json()["escolhidos"] == {"LUZ": "light.luminaria", "AR": "climate.ar", "VOZ": None}
    nomes = {d["tipo"] for d in cliente.get("/v1/dispositivos", headers=cab).json() if d["ativo"]}
    assert nomes == {"LUZ", "AR"}
    with SessaoLocal() as s:
        assert s.get(ConfigCasa, 1).aparelhos_pelo_app is True


def test_aparelho_do_tipo_errado(cliente, cab, ha_da_casa):
    r = cliente.put("/v1/casa/aparelhos", headers=cab, json={"LUZ": "climate.ar"})
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "APARELHO_INCOMPATIVEL"


def test_nao_troca_aparelhos_com_a_casa_ajustada(calibrado, cab, ha_da_casa):
    enviar(calibrado, cab, [(12, 76), (13, 76)])  # entra em LEVE e ajusta a luz
    r = calibrado.put("/v1/casa/aparelhos", headers=cab, json={"LUZ": "light.sala"})
    assert r.status_code == 409


def test_escolha_vale_para_as_acoes(calibrado, cab, ha_da_casa):
    calibrado.put("/v1/casa/aparelhos", headers=cab,
                  json={"LUZ": "light.luminaria", "AR": "climate.ar", "VOZ": None})
    d = enviar(calibrado, cab, [(12, 76), (13, 76)])
    assert d["acoes"][0]["status"] == "SUCESSO"
    assert any(c[2].get("entity_id") == "light.luminaria" for c in ha_da_casa.chamadas)


# ---------- testar ----------

def test_testar_luz_apaga_e_volta_como_estava(cliente, cab, ha_da_casa):
    d = cliente.post("/v1/casa/aparelhos/testar", headers=cab,
                     json={"tipo": "LUZ", "entity_id": "light.luminaria"}).json()
    assert d["ok"] is True and "apagou e acendeu" in d["mensagem"]
    servicos = [(c[0], c[1]) for c in ha_da_casa.chamadas]
    assert servicos == [("light", "turn_off"), ("light", "turn_on")]
    e = ha_da_casa.estados["light.luminaria"]
    assert e["state"] == "on" and e["attributes"]["color_temp_kelvin"] == 3809  # cor de antes


def test_testar_luz_desligada_acende_e_apaga(cliente, cab, ha_da_casa):
    ha_da_casa.estados["light.luminaria"]["state"] = "off"
    d = cliente.post("/v1/casa/aparelhos/testar", headers=cab,
                     json={"tipo": "LUZ", "entity_id": "light.luminaria"}).json()
    assert d["ok"] is True
    assert ha_da_casa.estados["light.luminaria"]["state"] == "off"


def test_testar_voz_fala(cliente, cab, ha_da_casa):
    d = cliente.post("/v1/casa/aparelhos/testar", headers=cab,
                     json={"tipo": "VOZ", "entity_id": "notify.echo_announce"}).json()
    assert d["ok"] is True
    assert ("notify", "send_message",
            {"entity_id": "notify.echo_announce", "message": FRASE_TESTE_VOZ}) in ha_da_casa.chamadas


def _servicos(ha):
    return [(c[1], c[2].get("hvac_mode", c[2].get("temperature"))) for c in ha.chamadas
            if c[0] == "climate"]


def test_testar_ar_desligado_liga_ventilacao_e_desliga(cliente, cab, ha_da_casa):
    d = cliente.post("/v1/casa/aparelhos/testar", headers=cab,
                     json={"tipo": "AR", "entity_id": "climate.ar"}).json()
    assert d["ok"] is True and "ventilação" in d["mensagem"]
    assert _servicos(ha_da_casa) == [("set_hvac_mode", "fan_only"), ("set_hvac_mode", "off")]
    assert ha_da_casa.estados["climate.ar"]["state"] == "off"


def test_testar_ar_ligado_muda_1_grau_e_volta(cliente, cab, ha_da_casa):
    ha_da_casa.estados["climate.ar"]["state"] = "cool"
    d = cliente.post("/v1/casa/aparelhos/testar", headers=cab,
                     json={"tipo": "AR", "entity_id": "climate.ar"}).json()
    assert d["ok"] is True and "27 °C" in d["mensagem"] and "26 °C" in d["mensagem"]
    e = ha_da_casa.estados["climate.ar"]
    assert e["state"] == "cool" and e["attributes"]["temperature"] == 26.0


def test_testar_aparelho_que_falha(cliente, cab, ha_da_casa):
    ha_da_casa.falhar.add("light.luminaria")
    d = cliente.post("/v1/casa/aparelhos/testar", headers=cab,
                     json={"tipo": "LUZ", "entity_id": "light.luminaria"}).json()
    assert d["ok"] is False


def test_sem_home_assistant(cliente, cab, ambiente):
    ambiente.ha = None
    r = cliente.get("/v1/casa/aparelhos", headers=cab)
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "SEM_HOME_ASSISTANT"


# ---------- página do código QR ----------

def test_pagina_de_pareamento_no_proprio_computador(cliente):
    r = cliente.get("/pareamento")  # o TestClient conta como o próprio computador
    assert r.status_code == 200 and "Conectar o app" in r.text and "qrcode" in r.text
