"""Testes da etapa 1: autenticação, consentimento, validação e idempotência (inclui T08)."""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import Amostra

FUSO_BR = timezone(timedelta(hours=-3))


def lote(amostras, lote_id=None):
    return {
        "lote_id": str(lote_id or uuid.uuid4()),
        "enviado_em": datetime.now(FUSO_BR).isoformat(),
        "amostras": amostras,
    }


def amostra(minutos_atras, fc=80, passos=0, fuso=FUSO_BR):
    momento = datetime.now(fuso).replace(microsecond=0) - timedelta(minutes=minutos_atras)
    return {"momento": momento.isoformat(), "fc_bpm": fc, "passos": passos}


def total_amostras():
    with SessaoLocal() as s:
        return s.scalar(select(func.count()).select_from(Amostra))


# ---------- saúde e autenticação ----------

def test_saude_sem_token(cliente):
    r = cliente.get("/v1/saude")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "banco": "ok"}


def test_sem_token_401(cliente):
    r = cliente.post("/v1/amostras", json=lote([amostra(20)]))
    assert r.status_code == 401
    assert r.json()["erro"]["codigo"] == "NAO_AUTORIZADO"


def test_token_errado_401(cliente):
    r = cliente.post(
        "/v1/amostras", json=lote([amostra(20)]), headers={"Authorization": "Bearer errado"}
    )
    assert r.status_code == 401


# ---------- consentimento (T08) ----------

def test_sem_consentimento_403(cliente, cab):
    r = cliente.post("/v1/amostras", json=lote([amostra(20)]), headers=cab)
    assert r.status_code == 403
    assert r.json()["erro"]["codigo"] == "SEM_CONSENTIMENTO"
    assert total_amostras() == 0


def test_registrar_e_revogar_consentimento(cliente, cab):
    r = cliente.post("/v1/consentimento", json={"aceito": True}, headers=cab)
    assert r.status_code == 200
    assert r.json()["aceito"] is True
    assert r.json()["consentimento_em"] is not None

    r = cliente.post("/v1/consentimento", json={"aceito": False}, headers=cab)
    assert r.json() == {"aceito": False, "consentimento_em": None}
    r = cliente.post("/v1/amostras", json=lote([amostra(20)]), headers=cab)
    assert r.status_code == 403


# ---------- envio válido e formato da resposta ----------

def test_envio_valido(com_consentimento, cab):
    corpo = lote([amostra(20, fc=88, passos=4), amostra(10, fc=91)])
    r = com_consentimento.post("/v1/amostras", json=corpo, headers=cab)
    assert r.status_code == 200
    d = r.json()
    assert d["lote_id"] == corpo["lote_id"]
    assert (d["recebidas"], d["duplicadas"]) == (2, 0)
    assert d["estado"] == "NORMAL" and d["estado_anterior"] == "NORMAL"
    assert d["mudou"] is False
    assert d["acoes"] == []
    assert d["notificacao"]["deve_notificar"] is False
    assert total_amostras() == 2


def test_lote_vazio_devolve_estado(com_consentimento, cab):
    r = com_consentimento.post("/v1/amostras", json=lote([]), headers=cab)
    assert r.status_code == 200
    assert (r.json()["recebidas"], r.json()["duplicadas"]) == (0, 0)


def test_recebido_em_gravado(com_consentimento, cab):
    com_consentimento.post("/v1/amostras", json=lote([amostra(15)]), headers=cab)
    with SessaoLocal() as s:
        a = s.scalars(select(Amostra)).one()
        # recebido_em > momento permite medir o atraso de sincronização (RNF01)
        assert a.recebido_em is not None and a.recebido_em > a.momento


# ---------- idempotência ----------

def test_reenvio_do_mesmo_lote_nao_duplica(com_consentimento, cab):
    corpo = lote([amostra(20), amostra(10)])
    com_consentimento.post("/v1/amostras", json=corpo, headers=cab)
    r = com_consentimento.post("/v1/amostras", json=corpo, headers=cab)
    assert (r.json()["recebidas"], r.json()["duplicadas"]) == (0, 2)
    assert total_amostras() == 2


def test_mesmo_instante_em_outro_fuso_e_duplicada(com_consentimento, cab):
    a = amostra(30)
    momento_utc = datetime.fromisoformat(a["momento"]).astimezone(timezone.utc).isoformat()
    com_consentimento.post("/v1/amostras", json=lote([a]), headers=cab)
    r = com_consentimento.post(
        "/v1/amostras", json=lote([{**a, "momento": momento_utc}]), headers=cab
    )
    assert (r.json()["recebidas"], r.json()["duplicadas"]) == (0, 1)


def test_repeticao_dentro_do_lote(com_consentimento, cab):
    a = amostra(25)
    r = com_consentimento.post("/v1/amostras", json=lote([a, a, amostra(5)]), headers=cab)
    assert (r.json()["recebidas"], r.json()["duplicadas"]) == (2, 1)


def test_sobreposicao_parcial(com_consentimento, cab):
    a, b, c = amostra(30), amostra(20), amostra(10)
    com_consentimento.post("/v1/amostras", json=lote([a, b]), headers=cab)
    r = com_consentimento.post("/v1/amostras", json=lote([b, c]), headers=cab)
    assert (r.json()["recebidas"], r.json()["duplicadas"]) == (1, 1)


# ---------- validação (400) ----------

def _erro_400(cliente, cab, corpo, campo_contem):
    r = cliente.post("/v1/amostras", json=corpo, headers=cab)
    assert r.status_code == 400, r.text
    erro = r.json()["erro"]
    assert erro["codigo"] in ("REQUISICAO_INVALIDA", "MOMENTO_NO_FUTURO")
    assert any(campo_contem in d["campo"] for d in erro["detalhes"]), erro
    assert total_amostras() == 0


def test_fc_abaixo_do_limite(com_consentimento, cab):
    _erro_400(com_consentimento, cab, lote([amostra(10, fc=25)]), "fc_bpm")


def test_fc_acima_do_limite(com_consentimento, cab):
    _erro_400(com_consentimento, cab, lote([amostra(10, fc=221)]), "fc_bpm")


def test_passos_negativos(com_consentimento, cab):
    _erro_400(com_consentimento, cab, lote([amostra(10, passos=-1)]), "passos")


def test_momento_sem_fuso(com_consentimento, cab):
    a = amostra(10)
    a["momento"] = a["momento"][:19]  # remove o "-03:00"
    _erro_400(com_consentimento, cab, lote([a]), "momento")


def test_momento_no_futuro(com_consentimento, cab):
    _erro_400(com_consentimento, cab, lote([amostra(-10)]), "momento")


def test_momento_pouco_adiantado_e_aceito(com_consentimento, cab):
    r = com_consentimento.post("/v1/amostras", json=lote([amostra(-2)]), headers=cab)
    assert r.status_code == 200


def test_lote_acima_de_500(com_consentimento, cab):
    _erro_400(com_consentimento, cab, lote([amostra(i + 1) for i in range(501)]), "amostras")


def test_lote_id_invalido(com_consentimento, cab):
    corpo = lote([amostra(10)])
    corpo["lote_id"] = "nao-e-uuid"
    _erro_400(com_consentimento, cab, corpo, "lote_id")
