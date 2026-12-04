"""Testes da etapa 3 com o banco e o Home Assistant simulado (T04, T06 e T07 em simulação)."""

from sqlalchemy import select, update

from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import AcaoExecutada, Dispositivo, Episodio, Preferencias, Snapshot
from tests.ajudantes import enviar

# Com mu = 70 e sigma_min = 3 (fixture "calibrado"):
#   76 bpm → z = 2 (LEVE após 2 janelas); 82 bpm → z = 4 (ELEVADO 20 min depois); 70 → z = 0.


def ir_para_leve(c, cab):
    return enviar(c, cab, [(12, 76), (13, 76)])


def ir_para_elevado(c, cab):
    return enviar(c, cab, [(12, 82), (13, 82), (14, 82), (15, 82)])


def voltar_ao_normal(c, cab, inicio):
    return enviar(c, cab, [(inicio + k, 70) for k in range(6)])


def acoes(d):
    return {a["tipo"]: a for a in d["acoes"]}


def luz(ambiente):
    # obter_estado também cobre o caso em que o aparelho nunca foi tocado no teste
    return ambiente.ha.obter_estado("light.teste")


def ar(ambiente):
    return ambiente.ha.obter_estado("climate.teste")


# ---------- configuração ----------

def test_dispositivos_vindos_do_env(cliente):
    with SessaoLocal() as s:
        ds = {d.tipo: (d.entity_id, d.ativo) for d in s.scalars(select(Dispositivo))}
    assert ds == {"LUZ": ("light.teste", True), "AR": ("climate.teste", True)}


def test_preferencias_padrao(cliente):
    with SessaoLocal() as s:
        p = s.scalars(select(Preferencias)).one()
    assert (p.tipo_som, p.luz_ativa, p.limite_temp_externa, p.temp_alvo_ar, p.pausado) == (
        "CELULAR", True, 28.0, 24.0, False)


# ---------- atuação (T04 em simulação) ----------

def test_leve_aciona_a_luz(calibrado, cab, ambiente):
    d = ir_para_leve(calibrado, cab)
    assert d["estado"] == "LEVE"
    assert acoes(d) == {"LUZ": {"tipo": "LUZ", "status": "SUCESSO", "motivo": None, "erro": None}}
    assert luz(ambiente)["attributes"]["color_temp_kelvin"] == 2700
    with SessaoLocal() as s:
        ep = s.scalars(select(Episodio)).one()
        assert ep.fim is None and ep.estado_max == "LEVE"
        a = s.scalars(select(AcaoExecutada)).one()
        assert a.sucesso and a.avaliacao_id is not None and a.concluida_em >= a.solicitada_em
        assert s.scalars(select(Snapshot)).one().estado_json["color_temp_kelvin"] == 3809


def test_elevado_com_calor_liga_o_ar(calibrado, cab, ambiente):
    ambiente.clima.temperatura = 31.0
    d = ir_para_elevado(calibrado, cab)
    assert d["estado"] == "ELEVADO"
    a = acoes(d)
    # subiu de NORMAL direto para ELEVADO no mesmo lote: luz + ar; voz sem aparelho
    assert a["LUZ"]["status"] == "SUCESSO" and a["AR"]["status"] == "SUCESSO"
    assert a["VOZ"] == {"tipo": "VOZ", "status": "IGNORADA",
                        "motivo": "dispositivo não configurado", "erro": None}
    assert ar(ambiente)["state"] == "cool" and ar(ambiente)["attributes"]["temperature"] == 24.0


def test_elevado_sem_calor_nao_liga_o_ar(calibrado, cab, ambiente):
    d = ir_para_elevado(calibrado, cab)  # clima simulado: 25 °C
    assert acoes(d)["AR"]["motivo"] == "temperatura externa abaixo do limite"
    assert ar(ambiente)["state"] == "off"


def test_luz_nao_e_repetida_ao_subir_para_elevado(calibrado, cab, ambiente):
    ir_para_leve(calibrado, cab)
    d = enviar(calibrado, cab, [(14, 82), (15, 82)])
    assert d["estado"] == "ELEVADO"
    assert "LUZ" not in acoes(d)
    with SessaoLocal() as s:
        assert s.scalars(select(Episodio)).one().estado_max == "ELEVADO"


# ---------- restauração (T06 em simulação) ----------

def test_volta_ao_normal_restaura(calibrado, cab, ambiente):
    ambiente.clima.temperatura = 31.0
    ir_para_elevado(calibrado, cab)
    d = voltar_ao_normal(calibrado, cab, 16)
    assert d["estado"] == "NORMAL"
    a = acoes(d)
    assert a["LUZ"]["status"] == a["AR"]["status"] == "SUCESSO"
    assert luz(ambiente)["attributes"]["color_temp_kelvin"] == 3809
    assert luz(ambiente)["attributes"]["brightness"] == 145
    assert ar(ambiente)["state"] == "off"
    with SessaoLocal() as s:
        ep = s.scalars(select(Episodio)).one()
        assert ep.fim is not None and ep.restaurado


def test_alteracao_manual_nao_e_desfeita(calibrado, cab, ambiente):
    ir_para_leve(calibrado, cab)
    # o usuário aumenta o brilho pelo app da lâmpada durante o episódio
    ambiente.ha.chamar_servico("light", "turn_on", {"entity_id": "light.teste",
                                                    "brightness_pct": 100})
    d = voltar_ao_normal(calibrado, cab, 14)
    assert acoes(d)["LUZ"]["status"] == "IGNORADA"
    assert luz(ambiente)["attributes"]["brightness"] == 255


def test_novo_episodio_apos_restaurar(calibrado, cab):
    ir_para_leve(calibrado, cab)
    voltar_ao_normal(calibrado, cab, 14)
    d = enviar(calibrado, cab, [(20, 76), (21, 76)])  # novo estresse, 20+ min depois
    assert d["estado"] == "LEVE" and acoes(d)["LUZ"]["status"] == "SUCESSO"
    with SessaoLocal() as s:
        assert len(s.scalars(select(Episodio)).all()) == 2


# ---------- tolerância a falhas (T07 em simulação) ----------

def test_falha_da_luz_nao_derruba_a_requisicao(calibrado, cab, ambiente):
    ambiente.ha.falhar.add("light.teste")
    d = ir_para_leve(calibrado, cab)
    assert d["estado"] == "LEVE"
    assert acoes(d)["LUZ"] == {"tipo": "LUZ", "status": "FALHA", "motivo": None,
                               "erro": "dispositivo indisponível"}
    with SessaoLocal() as s:
        a = s.scalars(select(AcaoExecutada)).one()
        assert a.sucesso is False and a.erro == "dispositivo indisponível"


def test_falha_de_um_aparelho_nao_impede_o_outro(calibrado, cab, ambiente):
    ambiente.clima.temperatura = 31.0
    ambiente.ha.falhar.add("light.teste")
    d = ir_para_elevado(calibrado, cab)
    assert acoes(d)["AR"]["status"] == "SUCESSO"


def test_clima_fora_do_ar(calibrado, cab, ambiente):
    ambiente.clima.temperatura = None  # API de clima falha
    d = ir_para_elevado(calibrado, cab)
    assert acoes(d)["AR"]["motivo"] == "temperatura externa indisponível"


def test_sem_home_assistant_configurado(calibrado, cab, ambiente):
    ambiente.ha = None
    d = ir_para_leve(calibrado, cab)
    assert acoes(d)["LUZ"]["status"] == "FALHA"
    assert acoes(d)["LUZ"]["erro"] == "Home Assistant não configurado"


# ---------- preferências ----------

def test_pausado_nao_aciona_nada(calibrado, cab, ambiente):
    with SessaoLocal() as s:
        s.execute(update(Preferencias).values(pausado=True))
        s.commit()
    d = ir_para_leve(calibrado, cab)
    assert d["estado"] == "LEVE" and d["acoes"] == []
    assert ambiente.ha.chamadas == []


def test_luz_desativada(calibrado, cab, ambiente):
    with SessaoLocal() as s:
        s.execute(update(Preferencias).values(luz_ativa=False))
        s.commit()
    d = ir_para_leve(calibrado, cab)
    assert acoes(d)["LUZ"] == {"tipo": "LUZ", "status": "IGNORADA",
                               "motivo": "desativada pelo usuário", "erro": None}
