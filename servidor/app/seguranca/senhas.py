"""Senhas, códigos de recuperação e tokens de sessão.

Senha: guardada só como hash scrypt com sal aleatório de 16 bytes (hashlib, sem bibliotecas
extras). O scrypt é lento e gasta memória de propósito: alguns milissegundos no login, mas caro
para quem tenta adivinhar bilhões de senhas. Formato guardado:
    scrypt$<n>$<r>$<p>$<sal em base64>$<hash em base64>

Códigos de recuperação: 8 códigos XXXX-XXXX de uso único, guardados com o mesmo scrypt.

Token de sessão: 32 bytes aleatórios (secrets). Guardamos só o SHA-256 dele: como o token já é
totalmente aleatório e longo, não há tabela pronta que ajude, então um hash rápido basta e
permite achar a sessão direto no banco.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets

N, R, P, TAMANHO = 2**14, 8, 1, 32
ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O, 1/I, para não confundir


def gerar_hash(segredo: str) -> str:
    sal = os.urandom(16)
    h = hashlib.scrypt(segredo.encode(), salt=sal, n=N, r=R, p=P, dklen=TAMANHO)
    return "$".join(["scrypt", str(N), str(R), str(P),
                     base64.b64encode(sal).decode(), base64.b64encode(h).decode()])


def conferir(segredo: str, guardado: str) -> bool:
    try:
        nome, n, r, p, sal_b64, hash_b64 = guardado.split("$")
        if nome != "scrypt":
            return False
        h = hashlib.scrypt(segredo.encode(), salt=base64.b64decode(sal_b64),
                           n=int(n), r=int(r), p=int(p), dklen=len(base64.b64decode(hash_b64)))
        return hmac.compare_digest(h, base64.b64decode(hash_b64))
    except (ValueError, TypeError):
        return False


def problemas_da_senha(senha: str) -> list[str]:
    """Regras mínimas (as mesmas que o app mostra ao criar a conta)."""
    problemas = []
    if len(senha) < 8:
        problemas.append("pelo menos 8 caracteres")
    if not re.search(r"[A-Za-zÀ-ÿ]", senha) or not re.search(r"\d", senha):
        problemas.append("letras e números")
    return problemas


def gerar_codigos(quantidade: int = 8) -> list[str]:
    def um() -> str:
        s = "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(8))
        return f"{s[:4]}-{s[4:]}"
    return [um() for _ in range(quantidade)]


def normalizar_codigo(codigo: str) -> str:
    """Aceita minúsculas, espaços e sem hífen: 'k7qf 2m9d' → 'K7QF-2M9D'."""
    s = re.sub(r"[^A-Za-z0-9]", "", codigo).upper()
    return f"{s[:4]}-{s[4:]}" if len(s) == 8 else s


def novo_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
