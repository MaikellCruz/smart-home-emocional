"""Testes das regras (T02), sem banco de dados.

1. Equivalência: a MaquinaDeEstados dá o mesmo resultado que a função `passo`
   da simulação original (tests/referencia/simulacao_regras.py), passo a passo.
2. Regressão estatística: os cenários da simulação, rodados com o código do servidor,
   reproduzem os números de tests/referencia/resultados_simulacao.json (com tolerância).
3. Cenários determinísticos, calibração, janelas e validação da configuração.
"""

import json
import random
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.inferencia.janelas import (
    CalibracaoInsuficiente,
    calcular_linha_base,
    inicio_da_janela,
    montar_janelas,
)
from app.inferencia.regras import (
    ELEVADO,
    LEVE,
    MOVIMENTO,
    NORMAL,
    SEM_LINHA_DE_BASE,
    InferidorPorRegras,
    Janela,
    LinhaDeBase,
    MaquinaDeEstados,
    RegrasConfig,
)
from tests.referencia import simulacao_regras as sim

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
BASE = LinhaDeBase(mu=sim.MU, sigma=sim.SIGMA)
REF = Path(__file__).parent / "referencia" / "resultados_simulacao.json"


def regras_da_simulacao(**mudancas) -> RegrasConfig:
    p = dict(sim.P, **mudancas)
    return RegrasConfig(
        max_passos=p["max_passos"], sigma_min=p["sigma_min"],
        z_leve=p["z_leve"], z_elevado=p["z_elev"],
        z_saida_leve=p["z_sai_leve"], z_saida_elevado=p["z_sai_elev"],
        seq_subida=p["seq_subida"], seq_descida=p["seq_descida"],
        tempo_min_mudanca_min=p["t_min_mudanca"],
    )


def janela(i: int, fc: float, passos: int = 0) -> Janela:
    ini = T0 + timedelta(minutes=10 * i)
    return Janela(ini, ini + timedelta(minutes=10), fc, passos, 1)


# ---------- 1. Equivalência com a simulação ----------

def test_equivalencia_com_a_simulacao():
    rng = random.Random(7)
    regras = regras_da_simulacao()
    inferidor = InferidorPorRegras()
    for _ in range(300):
        ref = sim.novo()
        maq = MaquinaDeEstados()
        nivel = 0.0
        for i in range(120):
            # FC com "degraus" de estresse aleatórios e movimento ocasional
            if rng.random() < 0.08:
                nivel = rng.choice([0, 0, 6, 10, 16, 25])
            fc = rng.gauss(sim.MU + nivel, sim.SIGMA)
            passos = 120 if rng.random() < 0.1 else rng.randint(0, 60)
            m_ref = sim.passo(ref, i * sim.STEP, fc, passos, sim.P)
            r = inferidor.avaliar(janela(i, fc, passos), BASE, maq, regras)
            assert maq.estado == ref["estado"]
            assert (maq.seq_subida, maq.seq_descida) == (ref["up"], ref["down"])
            assert r.mudou == (m_ref is not None)


# ---------- 2. Regressão estatística (mesmos cenários do TCC) ----------

class _Adaptador:
    """Faz a simulação original chamar o código do servidor no lugar de `passo`."""

    def __init__(self):
        self.inferidor = InferidorPorRegras()

    def passo(self, s, t, fc, passos, p):
        maq = s.setdefault("_maq", MaquinaDeEstados())
        regras = regras_da_simulacao(z_leve=p["z_leve"])
        ini = T0 + timedelta(minutes=t)
        r = self.inferidor.avaliar(
            Janela(ini, ini + timedelta(minutes=10), fc, passos, 1), BASE, maq, regras
        )
        return r.estado if r.mudou else None


@pytest.fixture
def simulacao_com_servidor(monkeypatch):
    monkeypatch.setattr(sim, "passo", _Adaptador().passo)
    return sim


@pytest.fixture(scope="module")
def ref():
    return json.loads(REF.read_text(encoding="utf-8"))


N = 2000  # a simulação do TCC usou 20 000; aqui basta para conferir com tolerância


def test_repouso_falsos_alarmes(simulacao_com_servidor, ref):
    prob, _ = sim.repouso(N, sim.P, random.Random(1))
    assert prob == pytest.approx(ref["limiares"]["1.5"]["falso_alarme_prob"], abs=0.04)


def test_repouso_falsos_alarmes_z_leve_2(simulacao_com_servidor, ref):
    prob, _ = sim.repouso(N, dict(sim.P, z_leve=2.0), random.Random(2))
    assert prob == pytest.approx(ref["limiares"]["2.0"]["falso_alarme_prob"], abs=0.015)


def test_estresse_leve_mais_10_bpm(simulacao_com_servidor, ref):
    e = sim.estresse(N, sim.P, random.Random(3), 10)
    assert e["det_leve"] == pytest.approx(ref["estresse10"]["det"], abs=0.02)
    assert statistics.median(e["leve"]) == pytest.approx(ref["estresse10"]["med"], abs=3)
    assert statistics.median(e["volta"]) == pytest.approx(ref["estresse10"]["volta_med"], abs=4)


def test_estresse_intenso_mais_16_bpm(simulacao_com_servidor, ref):
    e = sim.estresse(N, sim.P, random.Random(4), 16)
    assert e["det_elev"] == pytest.approx(ref["estresse16"]["det_elev"], abs=0.03)
    assert statistics.median(e["elev"]) == pytest.approx(ref["estresse16"]["elev_med"], abs=4)


def test_esforco_fisico_nao_gera_transicao(simulacao_com_servidor, ref):
    assert sim.movimento(500, sim.P, random.Random(5)) == ref["movimento_transicoes"] == 0


# ---------- 3. Cenários determinísticos ----------

def rodar(fcs, regras=None, passos=None, maq=None):
    regras = regras or RegrasConfig()
    maq = maq or MaquinaDeEstados()
    inf = InferidorPorRegras()
    estados = []
    for i, fc in enumerate(fcs):
        r = inf.avaliar(janela(i, fc, (passos or [0] * len(fcs))[i]), BASE, maq, regras)
        estados.append(r.estado)
    return estados, maq


def test_repouso_constante_fica_normal():
    estados, _ = rodar([70] * 48)
    assert set(estados) == {NORMAL}


def test_subida_exige_duas_janelas():
    # z = (77,5 - 70)/4 = 1,875 >= 1,5
    estados, _ = rodar([77.5, 70, 77.5, 77.5])
    assert estados == [NORMAL, NORMAL, NORMAL, LEVE]


def test_sobe_um_nivel_por_vez_e_respeita_20_min():
    # z = 4 (acima de z_elevado) desde o início: LEVE na 2ª janela, ELEVADO só 20 min depois
    estados, _ = rodar([86] * 6)
    assert estados == [NORMAL, LEVE, LEVE, ELEVADO, ELEVADO, ELEVADO]


def test_descida_exige_tres_janelas_abaixo_da_saida():
    estados, _ = rodar([86, 86, 70, 70, 70, 70])
    assert estados == [NORMAL, LEVE, LEVE, LEVE, NORMAL, NORMAL]


def test_histerese_entre_saida_e_entrada():
    # Em LEVE, z = 1,25 (entre 1,0 e 1,5) não faz descer
    estados, _ = rodar([86, 86] + [75] * 10)
    assert set(estados[2:]) == {LEVE}


def test_movimento_descarta_sem_mexer_nos_contadores():
    estados, maq = rodar([77.5, 95, 77.5], passos=[0, 120, 0])
    # a janela com 120 passos não conta nem zera a sequência
    assert estados == [NORMAL, NORMAL, LEVE]


def test_sem_linha_de_base_descarta():
    r = InferidorPorRegras().avaliar(janela(0, 90), None, MaquinaDeEstados(), RegrasConfig())
    assert (r.descartada, r.motivo, r.estado) == (True, SEM_LINHA_DE_BASE, NORMAL)


def test_motivo_movimento():
    r = InferidorPorRegras().avaliar(janela(0, 90, 81), BASE, MaquinaDeEstados(), RegrasConfig())
    assert (r.descartada, r.motivo) == (True, MOVIMENTO)


def test_estado_restaurado_continua_a_sequencia():
    # simula reinício do servidor: contadores persistidos são reaproveitados
    _, maq = rodar([77.5])
    copia = MaquinaDeEstados(maq.estado, maq.seq_subida, maq.seq_descida, maq.ultima_mudanca)
    r = InferidorPorRegras().avaliar(janela(1, 77.5), BASE, copia, RegrasConfig())
    assert r.estado == LEVE and r.mudou


def test_sigma_minimo():
    assert LinhaDeBase(70, 1.0).z(76, 3.0) == pytest.approx(2.0)


# ---------- janelas e calibração ----------

def test_janelas_alinhadas_ao_relogio():
    br = timezone(timedelta(hours=-3))
    m = datetime(2026, 12, 4, 14, 17, 30, tzinfo=br)
    assert inicio_da_janela(m, 10) == datetime(2026, 12, 4, 17, 10, tzinfo=timezone.utc)


def test_montar_janelas_agrega():
    js = montar_janelas(
        [(T0 + timedelta(minutes=2), 80, 3), (T0 + timedelta(minutes=7), 90, 4),
         (T0 + timedelta(minutes=12), 70, 0)], 10,
    )
    assert [(j.fc_media, j.passos, j.qtd_amostras) for j in js] == [(85, 7, 2), (70, 0, 1)]


def test_calibracao_ok():
    js = [janela(i, 70 + (i % 3) - 1) for i in range(12)]
    r = calcular_linha_base(js, RegrasConfig())
    assert r.n_janelas == 12 and r.mu == pytest.approx(70.0)
    assert r.sigma == pytest.approx(statistics.stdev([j.fc_media for j in js]))


def test_calibracao_insuficiente():
    with pytest.raises(CalibracaoInsuficiente) as e:
        calcular_linha_base([janela(i, 70) for i in range(11)], RegrasConfig())
    assert e.value.codigo == "CALIBRACAO_INSUFICIENTE"


def test_calibracao_com_muito_movimento():
    js = [janela(i, 70, 120 if i % 3 else 0) for i in range(30)]
    with pytest.raises(CalibracaoInsuficiente) as e:
        calcular_linha_base(js, RegrasConfig())
    assert e.value.codigo == "MOVIMENTO_EXCESSIVO"


# ---------- validação da configuração ----------

def test_config_padrao_valida():
    assert RegrasConfig().validar() == []


@pytest.mark.parametrize(
    "mudanca",
    [dict(z_saida_leve=1.5), dict(z_saida_elevado=3.5), dict(z_leve=3.0), dict(sigma_min=0)],
)
def test_config_incoerente(mudanca):
    assert RegrasConfig(**mudanca).validar() != []
