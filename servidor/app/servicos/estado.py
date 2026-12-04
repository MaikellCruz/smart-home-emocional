"""Mudança de estado por decisão do usuário (autorrelato) ou do modo demonstração."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.persistencia.modelos import EstadoAtual
from app.servicos.acoes import ResultadoAcao, reagir
from app.servicos.ambiente import Ambiente


def forcar_estado(
    sessao: Session,
    usuario_id: int,
    novo: str,
    agora: datetime,
    ambiente: Ambiente,
    suspenso: bool = False,
) -> tuple[str, list[ResultadoAcao]]:
    """Leva a máquina ao estado `novo` (zerando as sequências) e reage como numa mudança normal.

    O instante da mudança é `agora`, então o tempo mínimo entre mudanças passa a contar daqui.
    Devolve (estado anterior, ações executadas ou restauradas). Não faz commit.
    """
    e = sessao.get(EstadoAtual, usuario_id)
    anterior = e.estado
    if novo == anterior:
        return anterior, []
    e.estado, e.seq_subida, e.seq_descida, e.ultima_mudanca = novo, 0, 0, agora
    sessao.flush()
    return anterior, reagir(sessao, usuario_id, anterior, novo, agora, None, ambiente, suspenso)
