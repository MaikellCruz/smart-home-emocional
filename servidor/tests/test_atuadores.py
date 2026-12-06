"""Testes da etapa 3 sem banco: atuadores, gerenciador (RNF07) e política de ações."""

import time

import pytest

from app.acoes.politica import LUZ_PARAMETROS, PoliticaDeAcoes, PreferenciasDados
from app.atuadores.atuadores import AtuadorArCondicionado, AtuadorLuz, AtuadorVoz
from app.atuadores.gerenciador import (
    FALHA,
    IGNORADA,
    SUCESSO,
    GerenciadorAtuadores,
    ItemRestauracao,
    Tarefa,
)
from app.inferencia.regras import ELEVADO, LEVE, NORMAL
from tests.fakes import HASimulado, estado_luz

TODOS = {"LUZ", "AR", "VOZ"}

AtuadorArCondicionado.ESPERA_ATUALIZACAO_S = 0  # nos testes não há nuvem para esperar


@pytest.fixture
def ha():
    return HASimulado()


# ---------- atuadores ----------

def test_luz_quente_com_temperatura_de_cor(ha):
    AtuadorLuz(ha, "light.luminaria").executar(LUZ_PARAMETROS)
    assert ha.chamadas[-1] == ("light", "turn_on", {
        "entity_id": "light.luminaria", "brightness_pct": 40, "color_temp_kelvin": 2700})


def test_luz_sem_temperatura_de_cor_usa_rgb(ha):
    ha.estados["light.rgb"] = estado_luz()
    ha.estados["light.rgb"]["attributes"]["supported_color_modes"] = ["hs"]
    AtuadorLuz(ha, "light.rgb").executar(LUZ_PARAMETROS)
    assert ha.chamadas[-1][2]["rgb_color"] == AtuadorLuz.RGB_QUENTE


def test_luz_captura_e_restaura(ha):
    luz = AtuadorLuz(ha, "light.l")
    snap = luz.capturar_estado()
    luz.executar(LUZ_PARAMETROS)
    assert ha.estados["light.l"]["attributes"]["color_temp_kelvin"] == 2700
    luz.restaurar(snap)
    a = ha.estados["light.l"]["attributes"]
    assert (a["brightness"], a["color_temp_kelvin"]) == (145, 3809)


def test_luz_desligada_e_restaurada_desligada(ha):
    ha.estados["light.l"] = estado_luz(state="off")
    luz = AtuadorLuz(ha, "light.l")
    snap = luz.capturar_estado()
    luz.executar(LUZ_PARAMETROS)
    luz.restaurar(snap)
    assert ha.estados["light.l"]["state"] == "off"


def test_ar_modo_frio_e_restauracao(ha):
    ar = AtuadorArCondicionado(ha, "climate.ar")
    snap = ar.capturar_estado()  # off, 25
    ar.executar({"modo": "cool", "temperatura": 24.0})
    assert ha.estados["climate.ar"]["state"] == "cool"
    assert ha.estados["climate.ar"]["attributes"]["temperature"] == 24.0
    ar.restaurar(snap)
    assert ha.estados["climate.ar"]["state"] == "off"


def test_voz(ha):
    AtuadorVoz(ha, "notify.echo").executar({"mensagem": "oi"})
    assert ha.chamadas[-1] == ("notify", "send_message",
                               {"entity_id": "notify.echo", "message": "oi"})


def test_corresponde_detecta_alteracao_manual(ha):
    luz = AtuadorLuz(ha, "light.l")
    luz.executar(LUZ_PARAMETROS)
    assert luz.corresponde(luz.capturar_estado(), LUZ_PARAMETROS)
    ha.chamar_servico("light", "turn_on", {"entity_id": "light.l", "brightness_pct": 100})
    assert not luz.corresponde(luz.capturar_estado(), LUZ_PARAMETROS)


# ---------- gerenciador (T07: tolerância a falhas) ----------

def tarefas(ha):
    return [
        Tarefa("LUZ", AtuadorLuz(ha, "light.l"), dict(LUZ_PARAMETROS), True),
        Tarefa("AR", AtuadorArCondicionado(ha, "climate.ar"),
               {"modo": "cool", "temperatura": 24.0}, True),
    ]


def test_executa_todos_e_captura_snapshot(ha):
    r = GerenciadorAtuadores().executar(tarefas(ha))
    assert [x.status for x in r] == [SUCESSO, SUCESSO]
    assert r[0].snapshot["color_temp_kelvin"] == 3809
    assert r[1].snapshot == {"state": "off", "temperature": 25.0}


def test_falha_de_um_nao_interrompe_os_outros(ha):
    ha.falhar.add("climate.ar")
    r = GerenciadorAtuadores().executar(tarefas(ha))
    assert (r[0].status, r[1].status) == (SUCESSO, FALHA)
    assert r[1].erro == "dispositivo indisponível"
    assert ha.estados["light.l"]["attributes"]["color_temp_kelvin"] == 2700


def test_tempo_limite(ha):
    ha.atraso_s = 0.5
    r = GerenciadorAtuadores(timeout_s=0.2).executar(tarefas(ha)[:1])
    assert r[0].status == FALHA and "tempo limite" in r[0].erro


def test_execucao_em_paralelo(ha):
    ha.atraso_s = 0.3
    ini = time.monotonic()
    GerenciadorAtuadores().executar(tarefas(ha))
    # sequencial levaria ~1,5 s (5 chamadas de 0,3 s); em paralelo, ~0,9 s
    assert time.monotonic() - ini < 1.3


def test_restauracao_respeita_alteracao_manual(ha):
    g = GerenciadorAtuadores()
    exec_ = g.executar(tarefas(ha))
    # usuário mexeu no ar durante o episódio
    ha.chamar_servico("climate", "set_temperature", {"entity_id": "climate.ar", "temperature": 20})
    itens = [
        ItemRestauracao("LUZ", AtuadorLuz(ha, "light.l"), exec_[0].snapshot, LUZ_PARAMETROS),
        ItemRestauracao("AR", AtuadorArCondicionado(ha, "climate.ar"), exec_[1].snapshot,
                        {"modo": "cool", "temperatura": 24.0}),
    ]
    r = g.restaurar(itens)
    assert (r[0].status, r[1].status) == (SUCESSO, IGNORADA)
    assert ha.estados["light.l"]["attributes"]["color_temp_kelvin"] == 3809
    assert ha.estados["climate.ar"]["attributes"]["temperature"] == 20


# ---------- política de ações (estado × preferências × temperatura) ----------

def decidir(estado, temp=30.0, tipos=TODOS, **prefs):
    return {
        a.tipo: (a.executar, a.motivo)
        for a in PoliticaDeAcoes().decidir(estado, PreferenciasDados(**prefs), temp, tipos)
    }


def test_normal_sem_acoes():
    assert decidir(NORMAL) == {}


def test_leve_so_luz():
    assert decidir(LEVE) == {"LUZ": (True, None)}


def test_elevado_quente_liga_ar_e_voz():
    assert decidir(ELEVADO, temp=30.0) == {
        "LUZ": (True, None), "VOZ": (True, None), "AR": (True, None)}


def test_elevado_temperatura_abaixo_do_limite():
    assert decidir(ELEVADO, temp=25.0)["AR"] == (False, "temperatura externa abaixo do limite")


def test_elevado_no_limite_liga_ar():
    assert decidir(ELEVADO, temp=28.0)["AR"] == (True, None)


def test_elevado_sem_clima():
    assert decidir(ELEVADO, temp=None)["AR"] == (False, "temperatura externa indisponível")


def test_pausado_lista_vazia():
    assert decidir(ELEVADO, pausado=True) == {}


def test_acao_desativada():
    assert decidir(LEVE, luz_ativa=False)["LUZ"] == (False, "desativada pelo usuário")


def test_sem_dispositivo_de_voz():
    assert decidir(ELEVADO, tipos={"LUZ", "AR"})["VOZ"] == (False, "dispositivo não configurado")


def test_rotina_alexa_escolhida():
    assert decidir(ELEVADO, tipo_som="ROTINA_ALEXA")["ROTINA"][0] is False


def test_parametros_do_ar_seguem_preferencia():
    acoes = PoliticaDeAcoes().decidir(
        ELEVADO, PreferenciasDados(temp_alvo_ar=23.5), 31.0, TODOS)
    ar = next(a for a in acoes if a.tipo == "AR")
    assert ar.parametros == {"modo": "cool", "temperatura": 23.5}


def test_restaura_mesmo_com_atraso_da_nuvem(ha):
    """O comando foi aceito, mas o estado ainda aparece como antes: restaura mesmo assim."""
    g = GerenciadorAtuadores()
    ar = AtuadorArCondicionado(ha, "climate.ar")
    ha.estados["climate.ar"] = {"state": "cool", "attributes": {"temperature": 25.0}}
    snap = ar.capturar_estado()
    # simula a nuvem da LG: aceitou o comando, mas o Home Assistant ainda mostra 25
    r = g.restaurar([ItemRestauracao("AR", ar, snap, {"modo": "cool", "temperatura": 24.0})])
    assert r[0].status == SUCESSO
    assert ha.chamadas[-1] == ("climate", "set_temperature",
                               {"entity_id": "climate.ar", "temperature": 25.0})


def test_igual_ao_snapshot():
    ha = HASimulado()
    luz = AtuadorLuz(ha, "light.l")
    snap = luz.capturar_estado()
    assert luz.igual_ao_snapshot(luz.capturar_estado(), snap)
    luz.executar(LUZ_PARAMETROS)
    assert not luz.igual_ao_snapshot(luz.capturar_estado(), snap)


def test_ar_pede_atualizacao_antes_de_fotografar(ha, monkeypatch):
    monkeypatch.setattr(AtuadorArCondicionado, "ESPERA_ATUALIZACAO_S", 0)
    AtuadorArCondicionado(ha, "climate.ar").capturar_estado()
    assert ha.chamadas[0] == ("homeassistant", "update_entity", {"entity_id": "climate.ar"})
