"""Teste com os aparelhos REAIS (T04 e T06): aciona, espera, restaura e mede os tempos.

Uso (na pasta "servidor", com o ambiente virtual ativo):
    python -m scripts.testar_aparelhos conexao
    python -m scripts.testar_aparelhos clima
    python -m scripts.testar_aparelhos luz  [--repeticoes 5] [--espera 5]
    python -m scripts.testar_aparelhos ar   [--repeticoes 3] [--espera 10]

Lê HA_URL, HA_TOKEN e HA_ENTIDADE_* do .env. Não usa o banco.
Cada repetição: captura o estado → executa a ação → espera → confere → restaura.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time

from app.acoes.politica import LUZ_PARAMETROS
from app.atuadores.atuadores import AtuadorArCondicionado, AtuadorLuz
from app.atuadores.cliente_ha import ClienteHomeAssistant
from app.atuadores.erros import ErroHomeAssistant
from app.clima.cliente import ClienteClima
from app.clima.erros import ErroClima
from app.config import obter_config


def cronometrar(funcao) -> float:
    ini = time.perf_counter()
    funcao()
    return time.perf_counter() - ini


def testar(atuador, parametros, repeticoes: int, espera: float) -> None:
    tempos_acao, tempos_rest, falhas = [], [], 0
    for n in range(1, repeticoes + 1):
        print(f"\n[{n}/{repeticoes}] {atuador.tipo} ({atuador.entity_id})")
        try:
            snap = atuador.capturar_estado()
            print(f"  antes:      {snap}")
            t = cronometrar(lambda: atuador.executar(parametros))
            tempos_acao.append(t)
            print(f"  ação enviada em {t:.2f} s; aguardando {espera:.0f} s...")
            time.sleep(espera)
            depois = atuador.capturar_estado()
            ok = atuador.corresponde(depois, parametros)
            print(f"  depois:     {depois}  → {'OK' if ok else 'NÃO CONFERE'}")
            t = cronometrar(lambda: atuador.restaurar(snap))
            tempos_rest.append(t)
            time.sleep(espera)
            print(f"  restaurado em {t:.2f} s: {atuador.capturar_estado()}")
            falhas += 0 if ok else 1
        except ErroHomeAssistant as e:
            falhas += 1
            print(f"  FALHA: {e}")
    if tempos_acao:
        print(f"\nResumo {atuador.tipo}: {repeticoes - falhas}/{repeticoes} com sucesso; "
              f"tempo da ação: mediana {statistics.median(tempos_acao):.2f} s, "
              f"máx. {max(tempos_acao):.2f} s; restauração: mediana "
              f"{statistics.median(tempos_rest):.2f} s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("alvo", choices=["conexao", "clima", "luz", "ar"])
    ap.add_argument("--repeticoes", type=int, default=1)
    ap.add_argument("--espera", type=float, default=5.0,
                    help="segundos entre o comando e a conferência")
    a = ap.parse_args()
    cfg = obter_config()

    if a.alvo == "clima":
        try:
            print(f"Temperatura externa ({cfg.latitude}, {cfg.longitude}): "
                  f"{ClienteClima(cfg.latitude, cfg.longitude).temperatura_atual()} °C")
            return 0
        except ErroClima as e:
            print(f"FALHA: {e}")
            return 1

    if not (cfg.ha_url and cfg.ha_token):
        print("Defina HA_URL e HA_TOKEN no .env.")
        return 1
    ha = ClienteHomeAssistant(cfg.ha_url, cfg.ha_token, cfg.ha_timeout_s)

    if a.alvo == "conexao":
        for tipo, eid in [("LUZ", cfg.ha_entidade_luz), ("AR", cfg.ha_entidade_ar),
                          ("VOZ", cfg.ha_entidade_voz)]:
            if not eid:
                print(f"{tipo}: não configurado no .env")
                continue
            try:
                print(f"{tipo}: {eid} → estado '{ha.obter_estado(eid)['state']}'")
            except ErroHomeAssistant as e:
                print(f"{tipo}: {eid} → FALHA: {e}")
        return 0

    if a.alvo == "luz":
        if not cfg.ha_entidade_luz:
            print("Defina HA_ENTIDADE_LUZ no .env.")
            return 1
        testar(AtuadorLuz(ha, cfg.ha_entidade_luz), LUZ_PARAMETROS, a.repeticoes, a.espera)
    else:
        if not cfg.ha_entidade_ar:
            print("Defina HA_ENTIDADE_AR no .env.")
            return 1
        testar(AtuadorArCondicionado(ha, cfg.ha_entidade_ar),
               {"modo": "cool", "temperatura": 24.0}, a.repeticoes, a.espera)
    return 0


if __name__ == "__main__":
    sys.exit(main())
