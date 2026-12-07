"""PoliticaDeAcoes: decide O QUE fazer, sem acionar nada (testável isoladamente).

Tabela 14 do TCC / seção 7.1 da especificação:
- NORMAL: nenhuma ação.
- LEVE: luz mais quente com brilho reduzido.
- ELEVADO: as de LEVE + aviso por voz + rotina da Alexa (se escolhida)
  + ar-condicionado se a temperatura externa >= limite.
Automações pausadas → lista vazia.
Horário de silêncio → luz, voz e rotina da Alexa ficam IGNORADAS (motivo "horário de
silêncio"); o ar-condicionado continua permitido (não acorda ninguém) e a notificação
no celular continua.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time
from typing import Any

from app.inferencia.regras import ELEVADO, LEVE

MENSAGEM_VOZ = (
    "Olá. Sua frequência cardíaca está um pouco acima do seu padrão. "
    "Que tal fazer uma pausa? Respire fundo, devagar, algumas vezes. Está tudo bem."
)
LUZ_PARAMETROS = {"temperatura_cor_k": 2700, "brilho_pct": 40}
SILENCIO = "horário de silêncio"
SILENCIOSAS = {"LUZ", "VOZ", "ROTINA"}


def em_silencio(agora_local: time, inicio: time, fim: time) -> bool:
    """True se agora_local está em [inicio, fim). Se inicio > fim, a faixa passa da meia-noite."""
    if inicio == fim:
        return False
    if inicio < fim:
        return inicio <= agora_local < fim
    return agora_local >= inicio or agora_local < fim


@dataclass
class PreferenciasDados:
    tipo_som: str = "CELULAR"  # ROTINA_ALEXA, CELULAR ou NENHUM
    nome_rotina_alexa: str | None = None
    luz_ativa: bool = True
    ar_ativo: bool = True
    voz_ativa: bool = True
    limite_temp_externa: float = 28.0
    temp_alvo_ar: float = 24.0
    pausado: bool = False


@dataclass
class AcaoPlanejada:
    tipo: str  # LUZ, AR, VOZ, ROTINA
    executar: bool
    parametros: dict[str, Any] = field(default_factory=dict)
    motivo: str | None = None  # por que foi ignorada


class PoliticaDeAcoes:
    def decidir(
        self,
        estado: str,
        prefs: PreferenciasDados,
        temp_externa: float | None,
        tipos_disponiveis: set[str],
        silencio: bool = False,
    ) -> list[AcaoPlanejada]:
        if prefs.pausado or estado not in (LEVE, ELEVADO):
            return []

        acoes: list[AcaoPlanejada] = []

        def adicionar(tipo: str, ativa: bool, parametros: dict[str, Any]) -> None:
            if not ativa:
                acoes.append(AcaoPlanejada(tipo, False, motivo="desativada pelo usuário"))
            elif silencio and tipo in SILENCIOSAS:
                acoes.append(AcaoPlanejada(tipo, False, motivo=SILENCIO))
            elif tipo not in tipos_disponiveis:
                acoes.append(AcaoPlanejada(tipo, False, motivo="dispositivo não configurado"))
            else:
                acoes.append(AcaoPlanejada(tipo, True, parametros))

        adicionar("LUZ", prefs.luz_ativa, dict(LUZ_PARAMETROS))
        if estado == ELEVADO:
            adicionar("VOZ", prefs.voz_ativa, {"mensagem": MENSAGEM_VOZ})
            if prefs.tipo_som == "ROTINA_ALEXA":
                acoes.append(AcaoPlanejada(
                    "ROTINA", False,
                    motivo=SILENCIO if silencio else "rotina da Alexa ainda não implementada"))
            if not prefs.ar_ativo:
                acoes.append(AcaoPlanejada("AR", False, motivo="desativada pelo usuário"))
            elif temp_externa is None:
                acoes.append(
                    AcaoPlanejada("AR", False, motivo="temperatura externa indisponível")
                )
            elif temp_externa < prefs.limite_temp_externa:
                acoes.append(
                    AcaoPlanejada("AR", False, motivo="temperatura externa abaixo do limite")
                )
            else:
                adicionar("AR", True, {"modo": "cool", "temperatura": prefs.temp_alvo_ar})
        return acoes
