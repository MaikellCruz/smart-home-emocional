"""Liga, desliga e instala atalhos do servidor do Smart Home Emocional no Windows.

Roda com o pythonw.exe do ambiente do servidor (.venv), então nenhuma janela preta aparece
e ninguém precisa abrir o PowerShell. Usado pelos atalhos da área de trabalho:

    pythonw smart_home.pyw ligar          → liga (ou só abre a página, se já estiver ligado)
    pythonw smart_home.pyw ligar /silencioso  → liga sem abrir o navegador (início do Windows)
    pythonw smart_home.pyw desligar
    pythonw smart_home.pyw instalar       → cria os atalhos (feito pelo "Instalar atalhos.bat")

Mensagens aparecem em caixas do próprio Windows. O registro do servidor fica em logs\\servidor.log.
"""

from __future__ import annotations

import ctypes
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

PASTA = Path(__file__).resolve().parent
SERVIDOR = PASTA.parent
PYTHON = SERVIDOR / ".venv" / "Scripts" / "python.exe"
PYTHONW = SERVIDOR / ".venv" / "Scripts" / "pythonw.exe"
ICONE = PASTA / "smart-home.ico"
LOG = SERVIDOR / "logs" / "servidor.log"
PORTA = 8000
PAGINA = f"http://localhost:{PORTA}/pareamento"
TITULO = "Smart Home Emocional"

SEM_JANELA = 0x08000000        # CREATE_NO_WINDOW
DESTACADO = 0x00000008          # DETACHED_PROCESS: continua rodando depois que este script fecha
NOVO_GRUPO = 0x00000200         # CREATE_NEW_PROCESS_GROUP


# MB_TOPMOST | MB_SETFOREGROUND: sem isso a caixa pode abrir escondida atrás das janelas
NA_FRENTE = 0x00040000 | 0x00010000


def aviso(texto: str, erro: bool = False) -> None:
    print(texto)
    ctypes.windll.user32.MessageBoxW(None, texto, TITULO, (0x10 if erro else 0x40) | NA_FRENTE)


def pergunta(texto: str) -> bool:
    print(texto)
    return ctypes.windll.user32.MessageBoxW(None, texto, TITULO, 0x24 | NA_FRENTE) == 6  # Sim


def respondendo() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/v1/saude", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def ligar(silencioso: bool) -> None:
    if not PYTHON.exists():
        aviso(f"Não encontrei o Python do servidor em:\n{PYTHON}\n\nInstale o servidor primeiro "
              "(veja o README).", erro=True)
        return
    if respondendo():
        if not silencioso:
            webbrowser.open(PAGINA)
        return
    LOG.parent.mkdir(exist_ok=True)
    log = open(LOG, "ab")
    log.write(f"\n===== {time.strftime('%d/%m/%Y %H:%M:%S')}: servidor ligado =====\n".encode())
    log.flush()
    subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", str(PORTA)],
        cwd=SERVIDOR, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        creationflags=SEM_JANELA | DESTACADO | NOVO_GRUPO, close_fds=True)
    for _ in range(40):  # até 40 s para subir (banco, Home Assistant…)
        time.sleep(1)
        if respondendo():
            if not silencioso:
                webbrowser.open(PAGINA)
            return
    aviso(f"O servidor não respondeu em 40 segundos.\nVou abrir o registro:\n{LOG}", erro=True)
    subprocess.Popen(["notepad.exe", str(LOG)])


def processos_na_porta() -> set[str]:
    """PIDs que estão OUVINDO na porta (funciona com o Windows em qualquer idioma)."""
    saida = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                           creationflags=SEM_JANELA).stdout.decode("mbcs", errors="ignore")
    pids = set()
    for linha in saida.splitlines():
        partes = linha.split()
        # Proto  Local  Remoto  Estado  PID  — quem está ouvindo tem o remoto 0.0.0.0:0
        if len(partes) >= 5 and partes[1].endswith(f":{PORTA}") and partes[2] in ("0.0.0.0:0", "[::]:0"):
            pids.add(partes[-1])
    return pids


def desligar() -> None:
    pids = processos_na_porta()
    for pid in pids:
        subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True, creationflags=SEM_JANELA)
    aviso("Servidor desligado." if pids else "O servidor já estava desligado.")


def _atalho(caminho: Path, argumentos: str, descricao: str) -> str:
    """Comando do Windows (via objeto COM WScript.Shell) para criar um atalho .lnk."""
    def q(s: str) -> str:
        return str(s).replace("'", "''")
    return (f"$a=$s.CreateShortcut('{q(caminho)}');$a.TargetPath='{q(PYTHONW)}';"
            f"$a.Arguments='\"{q(PASTA / 'smart_home.pyw')}\" {argumentos}';"
            f"$a.WorkingDirectory='{q(SERVIDOR)}';$a.Description='{q(descricao)}';"
            f"$a.IconLocation='{q(ICONE)},0';$a.Save();")


def _atalho_bat(caminho: Path, bat: Path, descricao: str) -> str:
    """Atalho que abre um .bat numa janela (precisa de console para digitar a senha)."""
    def q(s) -> str:
        return str(s).replace("'", "''")
    return (f"$a=$s.CreateShortcut('{q(caminho)}');$a.TargetPath='{q(bat)}';"
            f"$a.WorkingDirectory='{q(SERVIDOR)}';$a.Description='{q(descricao)}';"
            f"$a.IconLocation='{q(ICONE)},0';$a.Save();")


def instalar() -> None:
    import os
    mesa = Path(os.path.expandvars(r"%USERPROFILE%")) / "Desktop"
    if not mesa.exists():  # área de trabalho no OneDrive
        alt = Path(os.path.expandvars(r"%OneDrive%")) / "Desktop"
        mesa = alt if alt.exists() else mesa
    programas = Path(os.path.expandvars(r"%APPDATA%")) / "Microsoft/Windows/Start Menu/Programs"
    inicio = programas / "Startup"
    comandos = ["$s=New-Object -ComObject WScript.Shell;",
                _atalho(mesa / "Ligar Smart Home.lnk", "ligar", "Liga o servidor do Smart Home Emocional"),
                _atalho(mesa / "Desligar Smart Home.lnk", "desligar", "Desliga o servidor"),
                _atalho(programas / "Smart Home Emocional.lnk", "ligar", "Liga o servidor"),
                _atalho_bat(programas / "Smart Home - Redefinir senha.lnk", PASTA / "Redefinir senha.bat",
                            "Troca a senha da conta pelo computador do servidor")]
    junto = pergunta("Ligar o servidor automaticamente quando o Windows iniciar?")
    if junto:
        comandos.append(_atalho(inicio / "Smart Home Emocional.lnk", "ligar /silencioso",
                                "Liga o servidor ao iniciar o Windows"))
    elif (inicio / "Smart Home Emocional.lnk").exists():
        (inicio / "Smart Home Emocional.lnk").unlink()
    # o usuário não vê o PowerShell: ele só é usado, escondido, para criar os atalhos
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "".join(comandos)],
                       capture_output=True, creationflags=SEM_JANELA)
    if r.returncode != 0:
        aviso("Não consegui criar os atalhos:\n" + r.stderr.decode("mbcs", errors="ignore")[:400], erro=True)
        return
    print("Atalhos criados em:", mesa)
    if pergunta("Impedir que o computador entre em suspensão quando estiver na tomada?\n\n"
                "(Suspenso, o servidor para e a casa não recebe os dados.)"):
        subprocess.run(["powercfg", "/change", "standby-timeout-ac", "0"], capture_output=True,
                       creationflags=SEM_JANELA)
    aviso("Pronto! Use o atalho \"Ligar Smart Home\" na área de trabalho."
          + ("\nEle também vai ligar sozinho quando o Windows iniciar." if junto else ""))
    if pergunta("Ligar o servidor agora?"):
        ligar(silencioso=False)


if __name__ == "__main__":
    acao = sys.argv[1] if len(sys.argv) > 1 else "ligar"
    silencioso = "/silencioso" in sys.argv
    try:
        {"ligar": lambda: ligar(silencioso), "desligar": desligar, "instalar": instalar}.get(
            acao, lambda: aviso(f"Ação desconhecida: {acao}", erro=True))()
    except Exception as e:  # noqa: BLE001 - sem console: registra e mostra o erro numa caixa
        import traceback

        detalhe = traceback.format_exc()
        try:
            LOG.parent.mkdir(exist_ok=True)
            with open(LOG.parent / "atalhos.log", "a", encoding="utf-8") as f:
                f.write(f"\n{time.strftime('%d/%m/%Y %H:%M:%S')} {acao}\n{detalhe}")
        except OSError:
            pass
        print(detalhe)
        aviso(f"Erro inesperado: {e}\n\nDetalhes em logs\\atalhos.log", erro=True)
