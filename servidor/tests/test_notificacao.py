"""Testes da montagem da notificação (sem banco)."""

from datetime import datetime, timedelta, timezone

from app.servicos.notificacao import montar_notificacao

AGORA = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)


def notif(estado="LEVE", anterior="NORMAL", acoes=(), som="CELULAR", ultima=None, **kw):
    return montar_notificacao(estado, anterior, list(acoes), som, ultima, AGORA, 30, **kw)


def test_normal_nao_notifica():
    assert notif(estado="NORMAL", anterior="LEVE").deve_notificar is False


def test_subida_para_leve_notifica_com_botoes():
    n = notif(acoes=["LUZ"])
    assert n.deve_notificar
    assert n.titulo == "Frequência cardíaca acima do habitual"
    assert n.mensagem.endswith("Ajustamos a luz.")
    assert [b.id for b in n.botoes] == ["TOCAR_AUDIO", "RESPIRAR", "ESTOU_BEM"]


def test_texto_nao_afirma_estresse():
    n = notif(estado="ELEVADO", anterior="LEVE")
    assert "estress" not in (n.titulo + n.mensagem).lower()


def test_varias_acoes_no_texto():
    n = notif(estado="ELEVADO", anterior="LEVE", acoes=["LUZ", "AR"])
    assert n.mensagem.endswith("Ajustamos a luz e o ar-condicionado.")


def test_sem_audio_no_celular_nao_mostra_o_botao():
    assert [b.id for b in notif(som="NENHUM").botoes] == ["RESPIRAR", "ESTOU_BEM"]


def test_mesmo_estado_dentro_do_intervalo_nao_repete():
    assert notif(anterior="LEVE", ultima=AGORA - timedelta(minutes=10)).deve_notificar is False


def test_mesmo_estado_apos_30_min_repete_como_lembrete():
    n = notif(anterior="LEVE", ultima=AGORA - timedelta(minutes=30))
    assert n.deve_notificar and "continua" in n.mensagem


def test_subida_ignora_o_intervalo():
    assert notif(estado="ELEVADO", anterior="LEVE",
                 ultima=AGORA - timedelta(minutes=5)).deve_notificar


def test_suspenso_nao_notifica():
    assert notif(suspenso=True).deve_notificar is False


def test_descida_de_elevado_para_leve_respeita_intervalo():
    assert notif(estado="LEVE", anterior="ELEVADO",
                 ultima=AGORA - timedelta(minutes=10)).deve_notificar is False
