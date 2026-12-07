"""Redefine a senha da conta pelo próprio computador do servidor (recuperação local).

Uso (na pasta "servidor", com o ambiente virtual ativo):
    python -m scripts.redefinir_senha

Quem tem acesso a este computador já tem acesso ao banco, então esta é a recuperação
"de última instância": não precisa de e-mail, código nem Google. Todas as sessões dos
aparelhos são encerradas e é preciso entrar de novo no app.
"""

from __future__ import annotations

import getpass
import sys
from datetime import datetime, timezone

from sqlalchemy import select

from app.persistencia import contas
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import Conta
from app.seguranca import senhas


def main() -> int:
    with SessaoLocal() as sessao:
        conta = sessao.scalars(select(Conta)).first()
        if conta is None:
            print("Ainda não existe conta neste servidor. Crie pelo app.")
            return 1
        print(f"Conta: {conta.nome} <{conta.email}>")
        nova = getpass.getpass("Nova senha (não aparece ao digitar): ")
        problemas = senhas.problemas_da_senha(nova)
        if problemas:
            print("A senha precisa ter " + " e ".join(problemas) + ".")
            return 1
        if getpass.getpass("Repita a nova senha: ") != nova:
            print("As senhas não são iguais. Nada foi alterado.")
            return 1
        agora = datetime.now(timezone.utc)
        conta.senha_hash, conta.senha_trocada_em = senhas.gerar_hash(nova), agora
        contas.registrar_acerto(conta)
        n = contas.encerrar_sessoes(sessao, conta.usuario_id)
        sessao.commit()
        print(f"Senha redefinida. {n} sessão(ões) encerrada(s): entre de novo no app.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
