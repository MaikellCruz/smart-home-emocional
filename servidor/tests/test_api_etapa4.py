"""Testes da etapa 4 com o banco e o Home Assistant simulado."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.config import obter_config
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import Amostra, Avaliacao, EstadoAtual, Episodio
from tests.ajudantes import enviar


def agora_iso(min_atras=0):
    return (datetime.now(timezone.utc) - timedelta(minutes=min_atras)).isoformat()


def leve(c, cab):
    return enviar(c, cab, [(12, 76), (13, 76)])


def relato(c, cab, tipo):
    r = c.post("/v1/autorrelato", json={"tipo": tipo, "momento": agora_iso()}, headers=cab)
    assert r.status_code == 200, r.text
    return r.json()


def contar(modelo):
    with SessaoLocal() as s:
        return s.scalar(select(func.count()).select_from(modelo))


# ---------- notificação na resposta das amostras ----------

def test_notificacao_ao_entrar_em_leve(calibrado, cab):
    n = leve(calibrado, cab)["notificacao"]
    assert n["deve_notificar"] is True
    assert n["titulo"] == "Frequência cardíaca acima do habitual"
    assert "Ajustamos a luz." in n["mensagem"]
    assert [b["id"] for b in n["botoes"]] == ["TOCAR_AUDIO", "RESPIRAR", "ESTOU_BEM"]


def test_sem_notificacao_em_normal(calibrado, cab):
    assert enviar(calibrado, cab, [(12, 70)])["notificacao"]["deve_notificar"] is False


def test_intervalo_minimo_entre_notificacoes(calibrado, cab):
    leve(calibrado, cab)
    assert enviar(calibrado, cab, [(14, 76)])["notificacao"]["deve_notificar"] is False
    with SessaoLocal() as s:  # finge que a última notificação foi há 31 min
        s.execute(update(EstadoAtual).values(
            ultima_notificacao=datetime.now(timezone.utc) - timedelta(minutes=31)))
        s.commit()
    n = enviar(calibrado, cab, [(15, 76)])["notificacao"]
    assert n["deve_notificar"] is True and "continua" in n["mensagem"]


# ---------- autorrelato ----------

def test_estou_bem_restaura_e_suspende(calibrado, cab, ambiente):
    leve(calibrado, cab)
    d = relato(calibrado, cab, "BEM")
    assert d["estado"] == "NORMAL" and d["acoes_suspensas_ate"] is not None
    assert d["acoes"][0]["tipo"] == "LUZ" and d["acoes"][0]["status"] == "SUCESSO"
    assert ambiente.ha.obter_estado("light.teste")["attributes"]["color_temp_kelvin"] == 3809


def test_suspensao_impede_acoes_e_avisos(calibrado, cab, ambiente):
    relato(calibrado, cab, "BEM")
    with SessaoLocal() as s:  # libera o tempo mínimo entre mudanças para o teste
        s.execute(update(EstadoAtual).values(ultima_mudanca=None))
        s.commit()
    d = leve(calibrado, cab)
    assert d["estado"] == "LEVE"
    assert d["acoes"] == [] and d["notificacao"]["deve_notificar"] is False
    assert ambiente.ha.chamadas == []


def test_estou_estressado_leva_a_leve_e_age(calibrado, cab, ambiente):
    d = relato(calibrado, cab, "ESTRESSADO")
    assert d["estado"] == "LEVE" and d["acoes_suspensas_ate"] is None
    assert d["acoes"][0]["status"] == "SUCESSO"


def test_estressado_nao_rebaixa_elevado(calibrado, cab):
    enviar(calibrado, cab, [(12, 82), (13, 82), (14, 82), (15, 82)])
    assert relato(calibrado, cab, "ESTRESSADO")["estado"] == "ELEVADO"


def test_autorrelato_no_futuro(com_consentimento, cab):
    r = com_consentimento.post("/v1/autorrelato",
                               json={"tipo": "BEM", "momento": agora_iso(-30)}, headers=cab)
    assert r.status_code == 400


def test_autorrelato_aparece_no_historico(calibrado, cab):
    relato(calibrado, cab, "ESTRESSADO")
    h = calibrado.get("/v1/historico", headers=cab).json()
    assert [r["tipo"] for r in h["autorrelatos"]] == ["ESTRESSADO"]


# ---------- preferências ----------

PREFS = {"tipo_som": "CELULAR", "nome_rotina_alexa": None, "luz_ativa": True, "ar_ativo": True,
         "voz_ativa": True, "limite_temp_externa": 28.0, "temp_alvo_ar": 24.0, "pausado": False}


def test_ler_e_gravar_preferencias(cliente, cab):
    assert cliente.get("/v1/preferencias", headers=cab).json() == PREFS
    novo = {**PREFS, "tipo_som": "NENHUM", "temp_alvo_ar": 23.5, "pausado": True}
    assert cliente.put("/v1/preferencias", json=novo, headers=cab).json() == novo
    assert cliente.get("/v1/preferencias", headers=cab).json() == novo


def test_rotina_alexa_exige_nome(cliente, cab):
    r = cliente.put("/v1/preferencias", json={**PREFS, "tipo_som": "ROTINA_ALEXA"}, headers=cab)
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "ROTINA_SEM_NOME"


def test_temperatura_fora_da_faixa(cliente, cab):
    r = cliente.put("/v1/preferencias", json={**PREFS, "temp_alvo_ar": 16}, headers=cab)
    assert r.status_code == 400


def test_sem_audio_no_celular_some_o_botao(calibrado, cab):
    calibrado.put("/v1/preferencias", json={**PREFS, "tipo_som": "NENHUM"}, headers=cab)
    assert [b["id"] for b in leve(calibrado, cab)["notificacao"]["botoes"]] == ["RESPIRAR", "ESTOU_BEM"]


# ---------- regras ----------

def test_ler_e_alterar_regras(calibrado, cab):
    regras = calibrado.get("/v1/regras", headers=cab).json()
    assert regras["z_leve"] == 1.5
    r = calibrado.put("/v1/regras", json={**regras, "z_leve": 2.5}, headers=cab)
    assert r.status_code == 200
    # 76 bpm → z = 2,0 deixa de bastar para entrar em LEVE
    assert leve(calibrado, cab)["estado"] == "NORMAL"


def test_regras_incoerentes(cliente, cab):
    regras = cliente.get("/v1/regras", headers=cab).json()
    r = cliente.put("/v1/regras", json={**regras, "z_saida_leve": 2.0}, headers=cab)
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "REGRAS_INCOERENTES"


# ---------- dispositivos, estado e histórico ----------

def test_dispositivos_sem_entity_id(cliente, cab):
    ds = cliente.get("/v1/dispositivos", headers=cab).json()
    assert {d["tipo"] for d in ds} == {"LUZ", "AR"}
    assert all("entity_id" not in d for d in ds)


def test_estado_para_o_painel(calibrado, cab):
    leve(calibrado, cab)
    e = calibrado.get("/v1/estado", headers=cab).json()
    assert e["estado"] == "LEVE" and e["calibrado"] is True and e["consentimento"] is True
    assert e["episodio_em_andamento"] is True and e["ultima_amostra"]["fc_bpm"] == 76
    assert "LUZ" in e["ajustes_ativos"] and e["padrao_bpm"] is not None


def test_historico(calibrado, cab):
    leve(calibrado, cab)
    h = calibrado.get("/v1/historico", headers=cab).json()
    assert len(h["avaliacoes"]) == 14  # 12 da calibração + 2
    assert h["avaliacoes"][-1]["estado"] == "LEVE"
    ep = h["episodios"][0]
    assert ep["estado_max"] == "LEVE" and ep["fim"] is None
    assert ep["acoes"][0]["tipo"] == "LUZ" and ep["acoes"][0]["duracao_s"] >= 0


def test_historico_data_sem_fuso(cliente, cab):
    r = cliente.get("/v1/historico", params={"inicio": "2026-12-01T10:00:00"}, headers=cab)
    assert r.status_code == 400


# ---------- desfazer ----------

def test_desfazer_sem_episodio(cliente, cab):
    assert cliente.post("/v1/episodios/atual/restaurar", headers=cab).status_code == 409


def test_desfazer_restaura(calibrado, cab, ambiente):
    leve(calibrado, cab)
    r = calibrado.post("/v1/episodios/atual/restaurar", headers=cab).json()
    assert r["restaurado"] is True and r["resultados"][0]["status"] == "SUCESSO"
    assert ambiente.ha.obter_estado("light.teste")["attributes"]["color_temp_kelvin"] == 3809
    with SessaoLocal() as s:
        assert s.scalars(select(Episodio)).one().fim is not None


# ---------- exclusão de dados e retenção (T08) ----------

def test_excluir_dados(calibrado, cab, ambiente):
    leve(calibrado, cab)
    r = calibrado.delete("/v1/dados", headers=cab).json()
    assert r["excluido"] is True and r["contagem"]["amostras"] == 14
    assert contar(Amostra) == contar(Avaliacao) == contar(Episodio) == 0
    e = calibrado.get("/v1/estado", headers=cab).json()
    assert e["estado"] == "NORMAL" and e["calibrado"] is False
    assert e["ajustes_ativos"] == [] and e["padrao_bpm"] is None
    # o ambiente foi restaurado antes de apagar
    assert ambiente.ha.obter_estado("light.teste")["attributes"]["color_temp_kelvin"] == 3809


def test_retencao_apaga_amostras_antigas(com_consentimento, cab):
    antiga = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    corpo = {"lote_id": "7c1e3b52-0f4a-4d6b-9a8e-2b1f5c7d9e01", "enviado_em": agora_iso(),
             "amostras": [{"momento": antiga, "fc_bpm": 70, "passos": 0}]}
    com_consentimento.post("/v1/amostras", json=corpo, headers=cab)
    assert contar(Amostra) == 1
    enviar(com_consentimento, cab, [(1, 70)])
    assert contar(Amostra) == 1  # a de 40 dias foi apagada; ficou a nova


# ---------- modo demonstração ----------

def test_demo_desligado(calibrado, cab):
    r = calibrado.post("/v1/demo/estado", json={"estado": "LEVE"}, headers=cab)
    assert r.status_code == 404


@pytest.fixture
def demo_ligado(monkeypatch):
    monkeypatch.setattr(obter_config(), "modo_demonstracao", True)


def test_demo_forca_estado_e_age(demo_ligado, calibrado, cab, ambiente):
    d = calibrado.post("/v1/demo/estado", json={"estado": "ELEVADO"}, headers=cab).json()
    assert d["estado"] == "ELEVADO" and d["mudou"] is True
    assert {a["tipo"] for a in d["acoes"]} >= {"LUZ", "AR"}
    assert d["notificacao"]["deve_notificar"] is True
    d = calibrado.post("/v1/demo/estado", json={"estado": "NORMAL"}, headers=cab).json()
    assert d["estado"] == "NORMAL"
    assert ambiente.ha.obter_estado("light.teste")["attributes"]["color_temp_kelvin"] == 3809
