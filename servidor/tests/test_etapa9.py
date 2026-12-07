"""Etapa 9: conta, login, sessões, recuperação de senha (código e Google)."""

from datetime import datetime, timedelta, timezone

import pytest

from app.api.rotas_conta import obter_verificador_google
from app.main import app
from app.persistencia.banco import SessaoLocal
from app.persistencia.modelos import CodigoRecuperacao, Conta, SessaoApp
from app.seguranca.google import ErroGoogle, IdentidadeGoogle, validar_campos

CONTA = {"nome": "Maikell", "email": "Maikell@Exemplo.com", "senha": "senha1234", "aparelho": "Poco M7 Pro"}


def criar(c, cab, **extra):
    r = c.post("/v1/conta/criar", json={**CONTA, **extra}, headers=cab)
    assert r.status_code == 201, r.text
    return r.json()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def entrar(c, senha="senha1234", email="maikell@exemplo.com", aparelho="Outro"):
    return c.post("/v1/conta/entrar", json={"email": email, "senha": senha, "aparelho": aparelho})


class GoogleSimulado:
    def verificar(self, id_token):
        if id_token.startswith("invalido"):
            raise ErroGoogle("token do Google inválido")
        return IdentidadeGoogle(sub=id_token[-6:], email="maikell@gmail.com")


@pytest.fixture
def google():
    app.dependency_overrides[obter_verificador_google] = lambda: GoogleSimulado()
    yield
    app.dependency_overrides.pop(obter_verificador_google, None)


TOKEN_G = "token-google-falso-xxxxxx-sub123"


# ---------- criação ----------

def test_estado_antes_e_depois(cliente, cab):
    e = cliente.get("/v1/conta/estado").json()
    assert e["existe"] is False and e["google_disponivel"] is True
    assert e["google_client_id"] == "cliente-teste.apps.googleusercontent.com"
    criar(cliente, cab)
    assert cliente.get("/v1/conta/estado").json()["existe"] is True


def test_criar_conta_devolve_sessao_e_8_codigos(cliente, cab):
    d = criar(cliente, cab)
    assert d["email"] == "maikell@exemplo.com" and len(d["codigos"]) == 8
    assert all(len(c) == 9 and c[4] == "-" for c in d["codigos"])
    assert cliente.get("/v1/estado", headers=bearer(d["token"])).status_code == 200


def test_senha_e_codigos_so_como_hash(cliente, cab):
    d = criar(cliente, cab)
    with SessaoLocal() as s:
        conta = s.get(Conta, 1)
        assert conta.senha_hash.startswith("scrypt$") and "senha1234" not in conta.senha_hash
        hashes = [c.codigo_hash for c in s.query(CodigoRecuperacao).all()]
        assert len(hashes) == 8 and not any(d["codigos"][0] in h for h in hashes)
        assert d["token"] not in s.query(SessaoApp).first().token_hash


def test_criar_exige_codigo_do_servidor(cliente):
    r = cliente.post("/v1/conta/criar", json=CONTA, headers=bearer("errado-errado-errado"))
    assert r.status_code == 401


def test_so_uma_conta(cliente, cab):
    criar(cliente, cab)
    r = cliente.post("/v1/conta/criar", json=CONTA, headers=cab)
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "CONTA_EXISTE"


@pytest.mark.parametrize("senha", ["curta1", "semnumeros", "12345678"])
def test_senha_fraca(cliente, cab, senha):
    r = cliente.post("/v1/conta/criar", json={**CONTA, "senha": senha}, headers=cab)
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "SENHA_FRACA"


# ---------- acesso depois da conta ----------

def test_codigo_do_servidor_deixa_de_abrir_os_dados(cliente, cab):
    criar(cliente, cab)
    r = cliente.get("/v1/estado", headers=cab)
    assert r.status_code == 401 and r.json()["erro"]["codigo"] == "SESSAO_INVALIDA"
    assert cliente.get("/v1/casa/ha", headers=cab).status_code == 401


def test_sem_conta_o_codigo_do_servidor_continua_valendo(cliente, cab):
    assert cliente.get("/v1/estado", headers=cab).status_code == 200


# ---------- entrar ----------

def test_entrar(cliente, cab):
    criar(cliente, cab)
    r = entrar(cliente)
    assert r.status_code == 200 and r.json()["codigos_restantes"] == 8
    assert cliente.get("/v1/estado", headers=bearer(r.json()["token"])).status_code == 200


def test_email_inexistente_e_senha_errada_dao_a_mesma_resposta(cliente, cab):
    criar(cliente, cab)
    a, b = entrar(cliente, email="ninguem@x.com"), entrar(cliente, senha="errada123")
    assert a.status_code == b.status_code == 401
    assert a.json()["erro"]["mensagem"] == b.json()["erro"]["mensagem"]


def test_cinco_erros_bloqueiam_por_15_minutos(cliente, cab):
    criar(cliente, cab)
    for _ in range(5):
        assert entrar(cliente, senha="errada123").status_code == 401
    r = entrar(cliente)  # até a senha certa é recusada durante o bloqueio
    assert r.status_code == 429 and r.json()["erro"]["codigo"] == "MUITAS_TENTATIVAS"
    with SessaoLocal() as s:
        conta = s.get(Conta, 1)
        conta.bloqueado_ate = datetime.now(timezone.utc) - timedelta(seconds=1)
        s.commit()
    assert entrar(cliente).status_code == 200


def test_sessao_expirada(cliente, cab):
    d = criar(cliente, cab)
    with SessaoLocal() as s:
        sess = s.query(SessaoApp).first()
        sess.expira_em = datetime.now(timezone.utc) - timedelta(minutes=1)
        s.commit()
    assert cliente.get("/v1/estado", headers=bearer(d["token"])).status_code == 401


# ---------- conta, senha, sessões ----------

def test_ler_conta_e_sessoes(cliente, cab):
    d = criar(cliente, cab)
    entrar(cliente)
    c = cliente.get("/v1/conta", headers=bearer(d["token"])).json()
    assert c["nome"] == "Maikell" and c["codigos_restantes"] == 8 and c["google_email"] is None
    assert [s["aparelho"] for s in c["sessoes"] if s["atual"]] == ["Poco M7 Pro"]
    assert len(c["sessoes"]) == 2


def test_trocar_senha_encerra_os_outros_aparelhos(cliente, cab):
    d = criar(cliente, cab)
    outro = entrar(cliente).json()["token"]
    r = cliente.post("/v1/conta/senha", headers=bearer(d["token"]),
                     json={"senha_atual": "errada123", "nova_senha": "nova12345"})
    assert r.status_code == 401
    r = cliente.post("/v1/conta/senha", headers=bearer(d["token"]),
                     json={"senha_atual": "senha1234", "nova_senha": "nova12345"})
    assert r.status_code == 204
    assert cliente.get("/v1/estado", headers=bearer(d["token"])).status_code == 200  # este continua
    assert cliente.get("/v1/estado", headers=bearer(outro)).status_code == 401
    assert entrar(cliente).status_code == 401 and entrar(cliente, senha="nova12345").status_code == 200


def test_encerrar_outro_aparelho_e_sair(cliente, cab):
    d = criar(cliente, cab)
    outro = entrar(cliente).json()["token"]
    sessoes = cliente.get("/v1/conta", headers=bearer(d["token"])).json()["sessoes"]
    alvo = [s["id"] for s in sessoes if not s["atual"]][0]
    assert cliente.delete(f"/v1/conta/sessoes/{alvo}", headers=bearer(d["token"])).status_code == 204
    assert cliente.get("/v1/estado", headers=bearer(outro)).status_code == 401
    assert cliente.post("/v1/conta/sair", headers=bearer(d["token"])).status_code == 204
    assert cliente.get("/v1/estado", headers=bearer(d["token"])).status_code == 401


def test_novos_codigos_exigem_a_senha(cliente, cab):
    d = criar(cliente, cab)
    r = cliente.post("/v1/conta/codigos", headers=bearer(d["token"]), json={"senha": "errada123"})
    assert r.status_code == 401
    novos = cliente.post("/v1/conta/codigos", headers=bearer(d["token"]), json={"senha": "senha1234"}).json()
    assert len(novos["codigos"]) == 8 and set(novos["codigos"]).isdisjoint(d["codigos"])


# ---------- recuperação com código ----------

def recuperar(c, codigo, nova="nova12345"):
    return c.post("/v1/conta/recuperar/codigo",
                  json={"email": "maikell@exemplo.com", "codigo": codigo, "nova_senha": nova})


def test_recuperar_com_codigo(cliente, cab):
    d = criar(cliente, cab)
    r = recuperar(cliente, d["codigos"][0].lower().replace("-", " "))  # aceita digitado de qualquer jeito
    assert r.status_code == 200, r.text
    assert r.json()["codigos_restantes"] == 7
    assert cliente.get("/v1/estado", headers=bearer(d["token"])).status_code == 401  # sessões antigas caem
    assert entrar(cliente, senha="nova12345").status_code == 200


def test_codigo_vale_uma_vez(cliente, cab):
    d = criar(cliente, cab)
    assert recuperar(cliente, d["codigos"][0]).status_code == 200
    r = recuperar(cliente, d["codigos"][0], "outra1234")
    assert r.status_code == 401 and r.json()["erro"]["codigo"] == "CODIGO_INVALIDO"


def test_codigo_errado_conta_como_tentativa(cliente, cab):
    criar(cliente, cab)
    for _ in range(5):
        recuperar(cliente, "AAAA-BBBB")
    assert recuperar(cliente, "AAAA-BBBB").status_code == 429


# ---------- Google ----------

def test_vincular_e_recuperar_com_google(cliente, cab, google):
    d = criar(cliente, cab)
    c = cliente.post("/v1/conta/google", headers=bearer(d["token"]), json={"id_token": TOKEN_G}).json()
    assert c["google_email"] == "maikell@gmail.com"
    r = cliente.post("/v1/conta/recuperar/google", json={"id_token": TOKEN_G, "nova_senha": "nova12345"})
    assert r.status_code == 200, r.text
    assert entrar(cliente, senha="nova12345").status_code == 200


def test_google_nao_vinculado(cliente, cab, google):
    criar(cliente, cab)
    r = cliente.post("/v1/conta/recuperar/google", json={"id_token": TOKEN_G, "nova_senha": "nova12345"})
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "GOOGLE_NAO_VINCULADO"


def test_token_do_google_invalido(cliente, cab, google):
    criar(cliente, cab)
    r = cliente.post("/v1/conta/recuperar/google",
                     json={"id_token": "invalido-xxxxxxxxxxxxxxxx", "nova_senha": "nova12345"})
    assert r.status_code == 401 and r.json()["erro"]["codigo"] == "GOOGLE_INVALIDO"


def test_desvincular_google(cliente, cab, google):
    d = criar(cliente, cab)
    cliente.post("/v1/conta/google", headers=bearer(d["token"]), json={"id_token": TOKEN_G})
    c = cliente.delete("/v1/conta/google", headers=bearer(d["token"])).json()
    assert c["google_email"] is None


def test_google_nao_configurado(cliente, cab):
    app.dependency_overrides[obter_verificador_google] = lambda: None
    try:
        criar(cliente, cab)
        r = cliente.post("/v1/conta/recuperar/google", json={"id_token": TOKEN_G, "nova_senha": "nova12345"})
        assert r.status_code == 503
    finally:
        app.dependency_overrides.pop(obter_verificador_google, None)


def test_campos_do_token_do_google():
    base = {"aud": "meu-app", "iss": "https://accounts.google.com", "exp": "2000",
            "email_verified": "true", "sub": "123", "email": "a@gmail.com"}
    assert validar_campos(base, "meu-app", agora=1000).sub == "123"
    for campo, valor in [("aud", "outro-app"), ("iss", "evil.com"), ("exp", "999"),
                         ("email_verified", "false"), ("sub", "")]:
        with pytest.raises(ErroGoogle):
            validar_campos({**base, campo: valor}, "meu-app", agora=1000)


# ---------- LGPD ----------

def test_exportacao_traz_a_conta_sem_segredos(cliente, cab):
    d = criar(cliente, cab)
    r = cliente.get("/v1/dados/exportar", headers=bearer(d["token"]))
    assert r.status_code == 200
    j = r.json()
    assert j["conta"]["email"] == "maikell@exemplo.com" and j["sessoes"][0]["aparelho"] == "Poco M7 Pro"
    assert "scrypt$" not in r.text and d["token"] not in r.text
