"""Cálculos das métricas do TCC (sem banco)."""

from datetime import datetime, timedelta, timezone

from app.metricas.calculos import (
    cobertura,
    fmt_min,
    fmt_pct,
    matriz,
    resumir,
    trechos,
)

T0 = datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc)


def test_resumir_mediana_e_p90():
    r = resumir([float(x) for x in range(1, 11)])  # 1..10
    assert r.n == 10 and r.mediana == 5.5 and abs(r.p90 - 9.1) < 1e-9
    assert r.minimo == 1 and r.maximo == 10
    assert resumir([]).n == 0 and resumir([]).mediana is None
    assert resumir([7.0]).p90 == 7.0


def test_cobertura_e_lacunas():
    # amostras a cada 10 min por 1 h, depois 50 min sem nada, depois mais uma
    m = [T0 + timedelta(minutes=10 * i) for i in range(6)] + [T0 + timedelta(minutes=100)]
    c = cobertura(m)
    assert c.janelas_esperadas == 11 and c.janelas_com_amostra == 7
    assert c.lacunas == [(T0 + timedelta(minutes=50), T0 + timedelta(minutes=100))]
    assert abs(c.taxa - 7 / 11) < 1e-9
    assert cobertura([]).taxa is None


def test_matriz_de_confusao():
    pares = [(True, True)] * 8 + [(True, False)] * 2 + [(False, False)] * 9 + [(False, True)]
    mt = matriz(pares)
    assert (mt.vp, mt.fn, mt.vn, mt.fp) == (8, 2, 9, 1)
    assert mt.sensibilidade == 0.8 and mt.especificidade == 0.9 and mt.acuracia == 0.85


def test_trechos_somam_o_total():
    t = trechos(T0, T0 + timedelta(minutes=22), T0 + timedelta(minutes=22, seconds=1),
                T0 + timedelta(minutes=22, seconds=1.5), T0 + timedelta(minutes=22, seconds=4))
    assert t.medicao_ate_servidor == 22 * 60 and t.execucao == 2.5
    parcial = t.medicao_ate_servidor + t.servidor_ate_decisao + t.decisao_ate_comando + t.execucao
    assert abs(parcial - t.total) < 1e-6


def test_formatos_em_portugues():
    assert fmt_min(90) == "1,5" and fmt_pct(0.825) == "82,5%" and fmt_min(None) == "—"
