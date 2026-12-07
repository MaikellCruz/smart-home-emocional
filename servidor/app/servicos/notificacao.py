"""Conteúdo da notificação devolvido ao app (o app não decide nada; só exibe).

Regras:
- só há notificação em LEVE ou ELEVADO e fora da suspensão pedida pelo usuário ("Estou bem");
- subida de nível notifica na hora;
- no mesmo estado, notifica de novo só depois de `cooldown_min` (padrão 30 min);
- textos cautelosos: descrevem a frequência cardíaca, nunca afirmam que a pessoa "está estressada".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.inferencia.regras import ELEVADO, LEVE

ORDEM = {"NORMAL": 0, LEVE: 1, ELEVADO: 2}
NOMES_ACAO = {"LUZ": "a luz", "AR": "o ar-condicionado", "VOZ": "um aviso no Echo Dot",
              "ROTINA": "a rotina da Alexa"}


@dataclass
class Botao:
    id: str
    rotulo: str


@dataclass
class NotificacaoDados:
    deve_notificar: bool
    titulo: str | None = None
    mensagem: str | None = None
    botoes: list[Botao] = field(default_factory=list)


def _lista(itens: list[str]) -> str:
    if len(itens) == 1:
        return itens[0]
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def montar_notificacao(
    estado: str,
    anterior: str,
    acoes_com_sucesso: list[str],
    tipo_som: str,
    ultima_notificacao: datetime | None,
    agora: datetime,
    cooldown_min: int,
    suspenso: bool = False,
    forcar: bool = False,
) -> NotificacaoDados:
    if estado not in (LEVE, ELEVADO) or suspenso:
        return NotificacaoDados(False)
    subiu = ORDEM[estado] > ORDEM.get(anterior, 0)
    vencido = ultima_notificacao is None or agora - ultima_notificacao >= timedelta(
        minutes=cooldown_min
    )
    if not (forcar or subiu or vencido):
        return NotificacaoDados(False)

    if estado == LEVE:
        titulo = "Frequência cardíaca acima do habitual"
        texto = "Sua frequência cardíaca está acima do seu padrão nos últimos minutos."
    else:
        titulo = "Frequência cardíaca bem acima do habitual"
        texto = ("Sua frequência cardíaca está bem acima do seu padrão. "
                 "Que tal uma pausa para respirar?")
    if not subiu and not forcar:
        texto = texto.replace("está", "continua", 1)
    if acoes_com_sucesso:
        feitos = [NOMES_ACAO[t] for t in acoes_com_sucesso if t in NOMES_ACAO]
        if feitos:
            texto += f" Ajustamos {_lista(feitos)}."

    botoes = []
    if tipo_som == "CELULAR":
        botoes.append(Botao("TOCAR_AUDIO", "Tocar áudio relaxante"))
    botoes.append(Botao("RESPIRAR", "Respirar"))  # respiração guiada no app (sem aparelhos)
    botoes.append(Botao("ESTOU_BEM", "Estou bem"))
    return NotificacaoDados(True, titulo, texto, botoes)
