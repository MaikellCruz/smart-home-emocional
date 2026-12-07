"""Etapa 7: horário de silêncio, "A casa ajudou?" e exportação dos dados (LGPD)."""

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select

from app.acoes.politica import SILENCIO, PoliticaDeAcoes, PreferenciasDados, em_silencio
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import FeedbackEpisodio
from tests.ajudantes import enviar


def leve(c, cab):
    return enviar(c, cab, [(12, 76), (13, 76)])


def relato(c, cab, tipo):
    r = c.post("/v1/autorrelato",
               json={"tipo": tipo, "momento": datetime.now(timezone.utc).isoformat()}, headers=cab)
    assert r.status_code == 200, r.text
    return r.json()


def silencio_agora(c, cab, ativo=True):
    """Liga um silêncio de 1 h antes a 1 h depois do horário local atual."""
    local = datetime.now().astimezone()
    corpo = {"ativo": ativo, "inicio": (local - timedelta(hours=1)).strftime("%H:%M"),
             "fim": (local + timedelta(hours=1)).strftime("%H:%M")}
    r = c.put("/v1/silencio", json=corpo, headers=cab)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- horário de silêncio: regra pura ----------

def test_faixa_no_mesmo_dia():
    assert em_silencio(time(14, 0), time(13, 0), time(15, 0))
    assert not em_silencio(time(15, 0), time(13, 0), time(15, 0))  # fim é exclusivo
    assert not em_silencio(time(12, 59), time(13, 0), time(15, 0))


def test_faixa_que_passa_da_meia_noite():
    assert em_silencio(time(23, 30), time(23, 0), time(7, 0))
    assert em_silencio(time(3, 0), time(23, 0), time(7, 0))
    assert not em_silencio(time(7, 0), time(23, 0), time(7, 0))
    assert not em_silencio(time(12, 0), time(23, 0), time(7, 0))


def test_inicio_igual_ao_fim_nunca_silencia():
    assert not em_silencio(time(10, 0), time(10, 0), time(10, 0))


def test_politica_em_silencio_poupa_luz_e_voz_mas_nao_o_ar():
    acoes = PoliticaDeAcoes().decidir("ELEVADO", PreferenciasDados(), 30.0,
                                      {"LUZ", "AR", "VOZ"}, silencio=True)
    por_tipo = {a.tipo: a for a in acoes}
    assert not por_tipo["LUZ"].executar and por_tipo["LUZ"].motivo == SILENCIO
    assert not por_tipo["VOZ"].executar and por_tipo["VOZ"].motivo == SILENCIO
    assert por_tipo["AR"].executar


# ---------- horário de silêncio: API ----------

def test_silencio_padrao_desligado(cliente, cab):
    assert cliente.get("/v1/silencio", headers=cab).json() == {
        "ativo": False, "inicio": "23:00", "fim": "07:00"}


def test_gravar_silencio(cliente, cab):
    novo = {"ativo": True, "inicio": "22:30", "fim": "06:45"}
    assert cliente.put("/v1/silencio", json=novo, headers=cab).json() == novo
    assert cliente.get("/v1/silencio", headers=cab).json() == novo


def test_silencio_invalido(cliente, cab):
    r = cliente.put("/v1/silencio", json={"ativo": True, "inicio": "22:00", "fim": "22:00"},
                    headers=cab)
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "SILENCIO_INVALIDO"
    r = cliente.put("/v1/silencio", json={"ativo": True, "inicio": "25:00", "fim": "07:00"},
                    headers=cab)
    assert r.status_code == 400


def test_silencio_ignora_a_luz_e_mantem_a_notificacao(calibrado, cab, ambiente):
    silencio_agora(calibrado, cab)
    d = leve(calibrado, cab)
    assert d["estado"] == "LEVE"
    assert d["acoes"] == [{"tipo": "LUZ", "status": "IGNORADA", "motivo": SILENCIO, "erro": None}]
    assert d["notificacao"]["deve_notificar"] is True
    assert not [c for c in ambiente.ha.chamadas if c[0] == "light"]
    assert calibrado.get("/v1/estado", headers=cab).json()["em_silencio"] is True


def test_silencio_desligado_nao_interfere(calibrado, cab):
    silencio_agora(calibrado, cab, ativo=False)
    d = leve(calibrado, cab)
    assert d["acoes"][0]["status"] == "SUCESSO"
    assert calibrado.get("/v1/estado", headers=cab).json()["em_silencio"] is False


# ---------- "A casa ajudou?" ----------

def test_pergunta_aparece_so_depois_que_o_episodio_termina(calibrado, cab):
    leve(calibrado, cab)
    assert calibrado.get("/v1/estado", headers=cab).json()["feedback_pendente"] is None
    relato(calibrado, cab, "BEM")  # restaura a casa e encerra o episódio
    p = calibrado.get("/v1/estado", headers=cab).json()["feedback_pendente"]
    assert p is not None and p["estado_max"] == "LEVE" and p["fim"] is not None


def test_responder_tira_a_pergunta_e_vai_para_o_historico(calibrado, cab):
    leve(calibrado, cab)
    relato(calibrado, cab, "BEM")
    ep = calibrado.get("/v1/estado", headers=cab).json()["feedback_pendente"]["id"]
    r = calibrado.post(f"/v1/episodios/{ep}/feedback", json={"ajudou": True}, headers=cab)
    assert r.status_code == 200 and r.json()["ajudou"] is True
    assert calibrado.get("/v1/estado", headers=cab).json()["feedback_pendente"] is None
    h = calibrado.get("/v1/historico", headers=cab).json()
    assert h["episodios"][0]["ajudou"] is True
    # pode mudar de ideia: troca a resposta, sem duplicar
    calibrado.post(f"/v1/episodios/{ep}/feedback", json={"ajudou": False}, headers=cab)
    with SessaoLocal() as s:
        assert s.scalar(select(func.count()).select_from(FeedbackEpisodio)) == 1
    assert calibrado.get("/v1/historico", headers=cab).json()["episodios"][0]["ajudou"] is False


def test_feedback_em_episodio_aberto_ou_inexistente(calibrado, cab):
    leve(calibrado, cab)
    h = calibrado.get("/v1/historico", headers=cab).json()
    ep = h["episodios"][0]["id"]
    r = calibrado.post(f"/v1/episodios/{ep}/feedback", json={"ajudou": True}, headers=cab)
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "EPISODIO_EM_ANDAMENTO"
    r = calibrado.post("/v1/episodios/9999/feedback", json={"ajudou": True}, headers=cab)
    assert r.status_code == 404


# ---------- exportação e exclusão ----------

def test_exportar_dados(calibrado, cab):
    leve(calibrado, cab)
    relato(calibrado, cab, "BEM")
    r = calibrado.get("/v1/dados/exportar", headers=cab)
    assert r.status_code == 200
    d = r.json()
    assert d["formato"] == "smart-home-emocional/1" and d["usuario"]["consentimento_em"]
    assert len(d["amostras"]) == 14 and len(d["linhas_de_base"]) == 1
    assert d["episodios"][0]["acoes"][0]["tipo"] == "LUZ"
    assert [r["tipo"] for r in d["autorrelatos"]] == ["BEM"]
    assert "entity_id" not in r.text


def test_exportar_exige_token(cliente):
    assert cliente.get("/v1/dados/exportar").status_code == 401


def test_excluir_dados_apaga_as_respostas(calibrado, cab):
    leve(calibrado, cab)
    relato(calibrado, cab, "BEM")
    ep = calibrado.get("/v1/estado", headers=cab).json()["feedback_pendente"]["id"]
    calibrado.post(f"/v1/episodios/{ep}/feedback", json={"ajudou": True}, headers=cab)
    r = calibrado.delete("/v1/dados", headers=cab)
    assert r.status_code == 200 and r.json()["contagem"]["feedbacks"] == 1
    with SessaoLocal() as s:
        assert s.scalar(select(func.count()).select_from(FeedbackEpisodio)) == 0
