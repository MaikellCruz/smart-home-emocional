"""Testes de segurança do servidor (auditoria): autenticação de todas as rotas, páginas só do
computador, cabeçalhos de segurança, segredos guardados só como hash e ausência de qualquer
rota ou código que execute comandos no computador."""

import ast
import pathlib

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api.seguranca import exigir_token, exigir_token_da_instalacao, sessao_atual
from app.main import app
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import Conta, SessaoApp

RAIZ = pathlib.Path(__file__).resolve().parent.parent
PROTECOES = {exigir_token, sessao_atual, exigir_token_da_instalacao}

# Rotas abertas de propósito (cada uma tem sua própria proteção, dita ao lado)
PUBLICAS = {
    ("GET", "/v1/saude"),                    # só diz "ok"
    ("GET", "/v1/servidor"),                 # identidade e nome do computador
    ("POST", "/v1/pareamento/codigo"),       # código de 6 dígitos, uso único, 5 erros → pausa
    ("GET", "/v1/pareamento/atual"),         # só no computador do servidor
    ("GET", "/v1/situacao"),                 # só no computador do servidor
    ("GET", "/pareamento"),                  # só no computador do servidor
    ("GET", "/"),                            # página de identificação do app (sem dados)
    ("GET", "/v1/casa/ha/retorno"),          # exige o "state" secreto de uso único
    ("GET", "/v1/conta/estado"),             # se existe conta (sem dados pessoais)
    ("POST", "/v1/conta/criar"),             # exige o código da instalação; 409 se já há conta
    ("POST", "/v1/conta/entrar"),            # senha; 5 erros → bloqueio de 15 min
    ("POST", "/v1/conta/recuperar/codigo"),  # código de recuperação de uso único
    ("POST", "/v1/conta/recuperar/google"),  # token do Google verificado
}


def _protegida(rota: APIRoute) -> bool:
    pilha = list(rota.dependant.dependencies)
    while pilha:
        d = pilha.pop()
        if d.call in PROTECOES:
            return True
        pilha.extend(d.dependencies)
    return False


def _rotas():
    for r in app.routes:
        if isinstance(r, APIRoute):
            for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                yield m, r.path, r


def test_toda_rota_e_protegida_ou_publica_de_proposito():
    sem_protecao = {(m, p) for m, p, r in _rotas() if not _protegida(r)}
    inesperadas = sem_protecao - PUBLICAS
    assert not inesperadas, f"Rotas sem autenticação: {sorted(inesperadas)}"


@pytest.mark.parametrize("metodo,caminho", sorted(
    (m, p) for m, p, r in _rotas() if _protegida(r)))
def test_rota_protegida_recusa_sem_token(cliente, metodo, caminho):
    caminho = caminho.replace("{episodio_id}", "1").replace("{sessao_id}", "1")
    r = cliente.request(metodo, caminho, json={})
    assert r.status_code == 401, f"{metodo} {caminho} → {r.status_code}"


def test_token_errado_nao_entra(cliente):
    r = cliente.get("/v1/estado", headers={"Authorization": "Bearer tentativa-qualquer"})
    assert r.status_code == 401


def _de_fora():
    try:
        return TestClient(app, client=("192.168.0.77", 50000))
    except TypeError:
        pytest.skip("esta versão do Starlette não deixa simular outro endereço")


@pytest.mark.parametrize("caminho", ["/docs", "/openapi.json", "/pareamento",
                                     "/v1/pareamento/atual", "/v1/situacao"])
def test_paginas_so_do_computador(cliente, caminho):
    de_fora = _de_fora()
    assert de_fora.get(caminho).status_code == 403
    assert cliente.get(caminho).status_code == 200  # no próprio computador abre


def test_cabecalhos_de_seguranca(cliente):
    r = cliente.get("/v1/saude")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Referrer-Policy"] == "no-referrer"


def test_senha_e_sessao_guardadas_so_como_hash(cliente, cab):
    senha = "senhaForte123"
    r = cliente.post("/v1/conta/criar", headers=cab,
                     json={"nome": "Teste", "email": "t@exemplo.com", "senha": senha})
    token = r.json()["token"]
    with SessaoLocal() as s:
        conta = s.query(Conta).one()
        assert senha not in conta.senha_hash and conta.senha_hash.startswith("scrypt$")
        assert all(token != x.token_hash for x in s.query(SessaoApp))
    exp = cliente.get("/v1/dados/exportar", headers={"Authorization": f"Bearer {token}"}).text
    assert "scrypt$" not in exp and token not in exp


def test_nenhum_codigo_do_servidor_executa_comandos_no_computador():
    """Nada em app/ chama o sistema operacional: subprocess, os.system, eval, exec…"""
    proibidas = {"system", "popen", "eval", "exec", "execv", "execvp", "spawnl", "startfile",
                 "run", "call", "check_output", "Popen"}
    achados = []
    for arq in (RAIZ / "app").rglob("*.py"):
        arvore = ast.parse(arq.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, (ast.Import, ast.ImportFrom)):
                nomes = [a.name for a in no.names] + ([no.module] if getattr(no, "module", None) else [])
                if any(n.split(".")[0] in ("subprocess", "pty", "ctypes", "pickle", "marshal")
                       for n in nomes):
                    achados.append(f"{arq.name}: importa {nomes}")
            if isinstance(no, ast.Call):
                f = no.func
                nome = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
                dono = getattr(getattr(f, "value", None), "id", "")
                if nome in ("eval", "exec") or (dono == "os" and nome in proibidas):
                    achados.append(f"{arq.name}:{no.lineno} chama {dono + '.' if dono else ''}{nome}")
    assert not achados, achados


def test_nenhum_sql_montado_com_texto():
    """Consultas só pelo ORM (parâmetros escapados); o único SQL em texto é o SELECT 1 da saúde."""
    for arq in (RAIZ / "app").rglob("*.py"):
        for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Call) and getattr(no.func, "id", "") == "text":
                assert isinstance(no.args[0], ast.Constant), f"{arq.name}:{no.lineno} SQL dinâmico"


def test_segredos_fora_do_git():
    linhas = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in [l.strip() for l in linhas]
