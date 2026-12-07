"""Verificação de segurança do computador do servidor (auditoria da etapa 10).

Uso (na pasta "servidor"; ou dois cliques em windows\\Verificar seguranca.bat):
    python -m scripts.verificar_seguranca

Confere, sem mudar nada e sem mostrar nenhum segredo na tela:
  1. força da senha do banco e do código de acesso (API_TOKEN);
  2. se o .env está fora do Git;
  3. se o PostgreSQL aceita conexões só deste computador;
  4. regras do firewall do Windows e o tipo da rede (privada/pública);
  5. se o servidor está sendo rodado como administrador (não deveria);
  6. se o usuário do Home Assistant usado pelo servidor é administrador;
  7. os testes automáticos de segurança (tests/test_seguranca.py) e de privacidade (T08).
Gera metricas\\seguranca_AAAA-MM-DD_HHMM.md com o resultado.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).resolve().parent.parent
SEM_JANELA = 0x08000000 if os.name == "nt" else 0
OK, ATENCAO, FALHA = "OK", "ATENÇÃO", "FALHA"


def rodar(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA, timeout=60)
        return (r.stdout + r.stderr).decode("mbcs" if os.name == "nt" else "utf-8", errors="ignore")
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"(não rodou: {e})"


def forca(segredo: str) -> tuple[str, str]:
    tipos = sum([any(c.islower() for c in segredo), any(c.isupper() for c in segredo),
                 any(c.isdigit() for c in segredo), any(not c.isalnum() for c in segredo)])
    if len(segredo) >= 16 and tipos >= 3:
        return OK, f"{len(segredo)} caracteres, {tipos} tipos"
    if len(segredo) >= 12 and tipos >= 2:
        return ATENCAO, f"{len(segredo)} caracteres, {tipos} tipos (use 16+ com letras, números e símbolos)"
    return FALHA, f"{len(segredo)} caracteres, {tipos} tipo(s): fraca, troque"


def verificar() -> list[tuple[str, str, str]]:
    from app.config import obter_config

    cfg = obter_config()
    itens: list[tuple[str, str, str]] = []

    # 1. segredos
    senha_bd = urlparse(cfg.database_url.replace("+psycopg", "")).password or ""
    s, d = forca(senha_bd)
    itens.append(("Senha do banco (PostgreSQL)", s, d))
    tok = cfg.api_token
    itens.append(("Código de acesso da instalação (API_TOKEN)",
                  OK if len(tok) >= 32 else FALHA,
                  f"{len(tok)} caracteres" + ("" if len(tok) >= 32 else ": gere outro com 32+")))

    # 2. .env fora do Git
    git = rodar(["git", "-C", str(RAIZ), "ls-files", "--error-unmatch", ".env"])
    if "did not match" in git or "não corresponde" in git:
        itens.append((".env fora do Git", OK, "o arquivo de segredos não é versionado"))
    elif "not a git repository" in git:
        itens.append((".env fora do Git", ATENCAO, "pasta sem Git: confira no repositório"))
    elif "(não rodou" in git:
        itens.append((".env fora do Git", ATENCAO, "Git não encontrado neste computador"))
    else:
        itens.append((".env fora do Git", FALHA, "o .env está no Git: remova com git rm --cached .env "
                                                 "e troque as senhas"))

    # 3. PostgreSQL só local
    if os.name == "nt":
        net = rodar(["netstat", "-ano", "-p", "TCP"])
        escuta = [l.split()[1] for l in net.splitlines()
                  if "LISTENING" in l or "ESCUTANDO" in l]
        pg = [e for e in escuta if e.endswith(":5432")]
        if not pg:
            itens.append(("PostgreSQL só neste computador", ATENCAO, "não achei a porta 5432 aberta"))
        elif all(e.startswith(("127.0.0.1", "[::1]")) for e in pg):
            itens.append(("PostgreSQL só neste computador", OK, "escuta só em 127.0.0.1"))
        else:
            itens.append(("PostgreSQL só neste computador", ATENCAO,
                          "escuta em todas as redes (" + ", ".join(pg) + "). No postgresql.conf use "
                          "listen_addresses = 'localhost' e reinicie o serviço"))
        srv = [e for e in escuta if e.endswith(f":{cfg.porta}")]
        itens.append((f"Servidor na porta {cfg.porta}", OK if srv else ATENCAO,
                      ("escutando em " + ", ".join(srv) + " (esperado: rede local, para o celular)")
                      if srv else "servidor desligado agora"))

        # 4. firewall e tipo de rede
        ps = ["powershell", "-NoProfile", "-Command"]
        # adaptadores virtuais (ex.: Topaz OFD Loopback, do módulo de segurança dos bancos;
        # VirtualBox, Hyper-V, VPN) não levam à rede do celular: ficam fora
        perfis = rodar(ps + ["Get-NetConnectionProfile | ForEach-Object { $_.InterfaceAlias + '|' + "
                             "$_.NetworkCategory + '|' + $_.IPv4Connectivity }"])
        virtuais = ("loopback", "virtual", "vethernet", "vmware", "hyper-v", "vpn", "tap", "wsl")
        reais = [l.split("|") for l in perfis.splitlines() if l.count("|") == 2
                 and not any(v in l.split("|")[0].lower() for v in virtuais)]
        publicas = [a for a, cat, _ in reais if cat.strip() == "Public"]
        if publicas:
            itens.append(("Tipo da rede atual", ATENCAO,
                          "Pública em " + ", ".join(publicas) + ": marque como Privada"))
        elif reais:
            itens.append(("Tipo da rede atual", OK, "Privada (" + ", ".join(a for a, _, _ in reais) + ")"))
        else:
            itens.append(("Tipo da rede atual", ATENCAO, "não consegui ler"))
        regras = rodar(ps + ["Get-NetFirewallRule -Direction Inbound -Enabled True | Where-Object "
                             "{ $_.Action -eq 'Allow' } | Get-NetFirewallPortFilter | Where-Object "
                             "{ $_.LocalPort -in @('8000','5353','5432') } | ForEach-Object { "
                             "$r = $_ | Get-NetFirewallRule; $r.DisplayName + '|' + $_.LocalPort + '|' + $r.Profile }"])
        linhas = [l for l in regras.splitlines() if "|" in l]
        abertas_pg = [l for l in linhas if "|5432|" in l]
        publicas = [l for l in linhas if l.endswith(("Public", "Any")) and "|5432|" not in l]
        if abertas_pg:
            itens.append(("Firewall: banco fechado para a rede", FALHA,
                          "há regra liberando a porta 5432: " + "; ".join(abertas_pg)))
        else:
            itens.append(("Firewall: banco fechado para a rede", OK, "nenhuma regra libera a 5432"))
        if publicas:
            itens.append(("Firewall: servidor só em rede privada", ATENCAO,
                          "regra também vale em rede pública: " + "; ".join(publicas)))
        elif linhas:
            itens.append(("Firewall: servidor só em rede privada", OK, f"{len(linhas)} regra(s), só Privada"))
        else:
            itens.append(("Firewall: servidor só em rede privada", ATENCAO,
                          "nenhuma regra por porta (o Windows pode ter liberado o python.exe inteiro)"))

        # 4b. busca automática: o app acha o servidor por mDNS (UDP 5353 de entrada)
        mdns = rodar(ps + ["Get-NetFirewallRule -Direction Inbound -Enabled True | Where-Object "
                           "{ $_.Action -eq 'Allow' -and $_.Profile -match 'Private|Any' } | "
                           "Get-NetFirewallPortFilter | Where-Object { $_.Protocol -eq 'UDP' -and "
                           "$_.LocalPort -eq '5353' } | Get-NetFirewallRule | Get-NetFirewallApplicationFilter | "
                           "ForEach-Object { $_.Program }"])
        progs = [l.strip() for l in mdns.splitlines() if l.strip()]
        if any(p.lower() == "any" for p in progs):
            itens.append(("Busca automática na rede (mDNS)", OK, "UDP 5353 liberada em rede privada"))
        else:
            itens.append(("Busca automática na rede (mDNS)", ATENCAO,
                          "UDP 5353 não liberada para o servidor: o app não acha o servidor sozinho. "
                          "Rode \"Liberar busca na rede.bat\""))

        # 5. administrador
        admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        itens.append(("Rodando sem ser administrador", ATENCAO if admin else OK,
                      "este terminal está como administrador: ligue o servidor pelo atalho normal"
                      if admin else "usuário comum: um invasor do servidor não ganha o computador todo"))

    # 6. Home Assistant: usuário administrador?
    itens.append(_ha_admin(cfg))
    return itens


def _ha_admin(cfg) -> tuple[str, str, str]:
    nome = "Usuário do Home Assistant usado pelo servidor"
    try:
        from sqlalchemy import select

        from app.persistencia.banco import SessaoLocal
        from app.persistencia.modelos import ConfigCasa

        with SessaoLocal() as s:
            casa = s.scalars(select(ConfigCasa)).first()
        url = (casa.ha_url if casa and casa.ha_url else cfg.ha_url) or ""
        token = (casa.ha_token if casa and casa.ha_token else cfg.ha_token) or ""
        if not url or not token:
            return nome, ATENCAO, "Home Assistant não configurado"
        info = asyncio.run(_usuario_ha(url.rstrip("/"), token))
    except Exception as e:  # noqa: BLE001
        return nome, ATENCAO, f"não consegui consultar ({type(e).__name__})"
    if info.get("is_admin"):
        return nome, ATENCAO, ("é administrador: se o servidor for invadido, a pessoa controla todo o "
                               "Home Assistant. Crie um usuário comum só para o Smart Home e entre com ele")
    return nome, OK, "usuário comum (sem poder de administrador)"


async def _usuario_ha(url: str, token: str) -> dict:
    import websockets

    ws_url = ("wss://" + url[8:] if url.startswith("https://") else "ws://" + url[7:]) + "/api/websocket"
    async with websockets.connect(ws_url, open_timeout=8) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(await ws.recv()).get("type") != "auth_ok":
            return {}
        await ws.send(json.dumps({"id": 1, "type": "auth/current_user"}))
        return json.loads(await ws.recv()).get("result") or {}


def main() -> int:
    print("Verificando a segurança (nenhum segredo é mostrado)…\n")
    itens = verificar()
    testes = rodar([sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-p", "no:cacheprovider",
                    "tests/test_seguranca.py", "tests/test_api_etapa1.py::test_sem_consentimento_403",
                    "tests/test_api_etapa4.py::test_excluir_dados", "tests/test_etapa9.py"]) \
        if (RAIZ / "tests").exists() else ""
    placar = [l for l in testes.splitlines() if " passed" in l or " failed" in l or " error" in l]
    falhou = any(" failed" in l or " error" in l for l in placar)
    itens.append(("Testes automáticos de segurança", FALHA if falhou or not placar else OK,
                  placar[-1].strip("= ") if placar else "não rodaram (veja a saída abaixo)"))

    largura = max(len(n) for n, _, _ in itens)
    for nome, st, det in itens:
        print(f"[{st:^8}] {nome.ljust(largura)}  {det}")
    pasta = RAIZ / "metricas"
    pasta.mkdir(exist_ok=True)
    arq = pasta / f"seguranca_{datetime.now():%Y-%m-%d_%H%M}.md"
    linhas = ["# Verificação de segurança — Smart Home Emocional",
              f"Gerado em {datetime.now():%d/%m/%Y %H:%M}. Nenhum segredo aparece neste arquivo.", "",
              "| Item | Situação | Detalhe |", "|---|---|---|"]
    linhas += [f"| {n} | {s} | {d} |" for n, s, d in itens]
    linhas += ["", "## Saída dos testes", "```", testes.strip()[-4000:], "```"]
    arq.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"\nRelatório: {arq}")
    return 1 if any(s == FALHA for _, s, _ in itens) else 0


if __name__ == "__main__":
    sys.exit(main())
