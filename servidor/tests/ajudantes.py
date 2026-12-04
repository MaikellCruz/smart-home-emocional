"""Funções comuns aos testes com banco."""

import uuid
from datetime import datetime, timedelta, timezone

from app.inferencia.janelas import inicio_da_janela

# Janela 0 = 8 h atrás, alinhada a 10 min. A amostra da janela i fica 2 min após o início.
P0 = inicio_da_janela(datetime.now(timezone.utc) - timedelta(hours=8), 10)


def momento(i: int) -> str:
    return (P0 + timedelta(minutes=10 * i + 2)).isoformat()


def enviar(cliente, cab, itens):
    """itens: lista de (i, fc) ou (i, fc, passos). Devolve o JSON da resposta (exige 200)."""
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
