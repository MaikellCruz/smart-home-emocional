"""Testes da etapa 2 com o banco: janelas, calibração, estado persistido e linha de base."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.inferencia.janelas import inicio_da_janela
from app.main import app
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import Avaliacao, EstadoAtual, LinhaBase, RegrasConfigModelo

# Janela 0 = 8 h atrás, alinhada a 10 min. A amostra da janela i fica 2 min após o início.
P0 = inicio_da_janela(datetime.now(timezone.utc) - timedelta(hours=8), 10)


def momento(i: int) -> str:
    return (P0 + timedelta(minutes=10 * i + 2)).isoformat()


def enviar(cliente, cab, itens):
    """itens: lista de (i, fc) ou (i, fc, passos)."""
    amostras = [
        {"momento": momento(it[0]), "fc_bpm": it[1], "passos": it[2] if len(it) > 2 else 0}
        for it in itens
    ]
    corpo = {
        "lote_id": str(uuid.uuid4()),
        "enviado_em": datetime.now(timezone.utc).isoformat(),
        "amostras": amostras,
    }
    r = cliente.post("/v1/amostras", json=corpo, headers=cab)
    assert r.status_code == 200, r.text
    return r.json()


def calibrar(cliente, cab, ini=0, fim=12):
    return cliente.post(
        "/v1/calibracao",
        json={
            "inicio": (P0 + timedelta(minutes=10 * ini)).isoformat(),
            "fim": (P0 + timedelta(minutes=10 * fim)).isoformat(),
        },
        headers=cab,
    )


@pytest.fixture
def calibrado(com_consentimento, cab):
    """12 janelas de repouso (69, 70, 71 bpm) → mu = 70; sigma pequeno, então vale sigma_min = 3."""
    enviar(com_consentimento, cab, [(i, 69 + i % 3) for i in range(12)])
    r = calibrar(com_consentimento, cab)
    assert r.status_code == 200, r.text
    return com_consentimento


def avaliacoes():
    with SessaoLocal() as s:
        return s.scalars(select(Avaliacao).order_by(Avaliacao.janela_inicio)).all()


# ---------- antes da calibração ----------

def test_regras_padrao_criadas(cliente):
    with SessaoLocal() as s:
        r = s.scalars(select(RegrasConfigModelo)).one()
        assert (r.z_leve, r.z_elevado, r.max_passos, r.janela_min) == (1.5, 3.0, 20, 10)


def test_sem_calibracao_janelas_descartadas(com_consentimento, cab):
    d = enviar(com_consentimento, cab, [(0, 90), (1, 95)])
    assert d["estado"] == "NORMAL" and d["z"] is None
    avs = avaliacoes()
    assert len(avs) == 2
    assert all(a.descartada and a.motivo_descarte == "SEM_LINHA_DE_BASE" for a in avs)


def test_get_calibracao_sem_base(com_consentimento, cab):
    r = com_consentimento.get("/v1/calibracao", headers=cab)
    assert r.json() == {"calibrado": False, "mu": None, "sigma": None, "n_janelas": None,
                        "origem": None, "vigente_desde": None}


# ---------- calibração ----------

def test_calibracao_ok(calibrado, cab):
    r = calibrado.get("/v1/calibracao", headers=cab)
    d = r.json()
    assert d["calibrado"] is True and d["origem"] == "CALIBRACAO"
    assert d["n_janelas"] == 12 and d["mu"] == pytest.approx(70.0)


def test_calibracao_insuficiente(com_consentimento, cab):
    enviar(com_consentimento, cab, [(i, 70) for i in range(11)])
    r = calibrar(com_consentimento, cab)
    assert r.status_code == 422
    assert r.json()["erro"]["codigo"] == "CALIBRACAO_INSUFICIENTE"


def test_calibracao_com_movimento(com_consentimento, cab):
    enviar(com_consentimento, cab, [(i, 70, 0 if i % 3 == 0 else 80) for i in range(30)])
    r = calibrar(com_consentimento, cab, 0, 30)
    assert r.status_code == 422
    assert r.json()["erro"]["codigo"] == "MOVIMENTO_EXCESSIVO"


def test_calibracao_periodo_invertido(com_consentimento, cab):
    r = calibrar(com_consentimento, cab, 12, 0)
    assert r.status_code == 400


def test_calibracao_exige_consentimento(cliente, cab):
    assert calibrar(cliente, cab).status_code == 403


# ---------- inferência ----------

def test_duas_janelas_altas_levam_a_leve(calibrado, cab):
    # z = (76 - 70) / 3 = 2,0 >= 1,5 em duas janelas seguidas
    d = enviar(calibrado, cab, [(12, 76), (13, 76)])
    assert (d["estado_anterior"], d["estado"], d["mudou"]) == ("NORMAL", "LEVE", True)
    assert d["z"] == pytest.approx(2.0)


def test_uma_janela_alta_nao_muda(calibrado, cab):
    d = enviar(calibrado, cab, [(12, 76), (13, 70)])
    assert d["estado"] == "NORMAL" and d["mudou"] is False


def test_movimento_nao_gera_estresse(calibrado, cab):
    d = enviar(calibrado, cab, [(12, 95, 60), (13, 95, 60), (14, 95, 60)])
    assert d["estado"] == "NORMAL"
    novas = [a for a in avaliacoes() if a.janela_inicio >= P0 + timedelta(minutes=120)]
    assert [a.motivo_descarte for a in novas] == ["MOVIMENTO"] * 3


def test_estado_sobrevive_ao_reinicio(calibrado, cab):
    enviar(calibrado, cab, [(12, 76)])  # 1ª janela alta (seq_subida = 1)
    with SessaoLocal() as s:
        assert s.scalars(select(EstadoAtual)).one().seq_subida == 1
    with TestClient(app) as reiniciado:  # novo ciclo de vida = servidor reiniciado
        d = enviar(reiniciado, cab, [(13, 76)])
    assert d["estado"] == "LEVE"


def test_amostra_atrasada_e_ignorada(calibrado, cab):
    enviar(calibrado, cab, [(13, 76)])
    d = enviar(calibrado, cab, [(12, 76)])  # chega depois da janela 13
    assert d["recebidas"] == 1 and d["estado"] == "NORMAL"
    inicios = [a.janela_inicio for a in avaliacoes()]
    assert P0 + timedelta(minutes=120) not in inicios


def test_reenvio_nao_reavalia(calibrado, cab):
    enviar(calibrado, cab, [(12, 76)])
    antes = len(avaliacoes())
    d = enviar(calibrado, cab, [(12, 76)])
    assert d["duplicadas"] == 1 and len(avaliacoes()) == antes


def test_chega_a_elevado_e_volta(calibrado, cab):
    # z = 4 por 4 janelas: LEVE na 2ª, ELEVADO na 4ª (20 min depois); depois repouso
    altas = [(12 + k, 82) for k in range(4)]
    d = enviar(calibrado, cab, altas)
    assert d["estado"] == "ELEVADO"
    d = enviar(calibrado, cab, [(16 + k, 70) for k in range(6)])
    # ELEVADO → LEVE após 3 janelas baixas; LEVE → NORMAL após mais 3
    assert d["estado"] == "NORMAL"


# ---------- atualização automática da linha de base ----------

def test_linha_base_atualizada_apos_24h(calibrado, cab):
    enviar(calibrado, cab, [(12 + k, 72) for k in range(12)])  # 12 janelas NORMAL a 72 bpm
    with SessaoLocal() as s:  # finge que a calibração foi há 25 h
        s.execute(update(LinhaBase).values(
            vigente_desde=datetime.now(timezone.utc) - timedelta(hours=25)))
        s.commit()
    enviar(calibrado, cab, [(24, 72)])
    d = calibrado.get("/v1/calibracao", headers=cab).json()
    assert d["origem"] == "ATUALIZACAO"
    assert d["mu"] == pytest.approx(72.0) and d["n_janelas"] == 12


def test_linha_base_nao_atualiza_antes_de_24h(calibrado, cab):
    enviar(calibrado, cab, [(12 + k, 72) for k in range(13)])
    assert calibrado.get("/v1/calibracao", headers=cab).json()["origem"] == "CALIBRACAO"
