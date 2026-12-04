"""Erro único para qualquer falha ao falar com o Home Assistant."""


class ErroHomeAssistant(Exception):
    """Falha de rede, tempo limite, token inválido, entidade inexistente etc.

    A mensagem é curta e em português, porque vai para o histórico e para o app.
    """
