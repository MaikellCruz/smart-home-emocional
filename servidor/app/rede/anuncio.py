"""Anuncia o servidor na rede local (mDNS, serviço _smarthomeemo._tcp) — etapa 10.

O app procura esse serviço: não é preciso digitar IP. A identidade (TXT "id") é fixa;
quando o IP do computador muda (troca de Wi-Fi, roteamento do celular), o anúncio é refeito.
"""

from __future__ import annotations

import logging
import socket
import threading

from app.rede.identidade import ip_da_rede

log = logging.getLogger(__name__)

TIPO = "_smarthomeemo._tcp.local."
INTERVALO_S = 15


def nome_do_servico(nome_pc: str) -> str:
    limpo = "".join(c for c in nome_pc if c.isalnum() or c in "-_ ")[:40] or "Servidor"
    return f"Smart Home Emocional {limpo}.{TIPO}"


class AnuncioRede:
    def __init__(self, servidor_id: str, nome_pc: str, porta: int) -> None:
        self.servidor_id = servidor_id
        self.nome_pc = nome_pc
        self.porta = porta
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._zc = None
        self._info = None
        self.ip_anunciado: str | None = None

    def iniciar(self) -> bool:
        try:
            import zeroconf  # noqa: F401
        except ImportError:
            log.warning("Biblioteca zeroconf ausente: o app não vai achar o servidor sozinho.")
            return False
        self._thread = threading.Thread(target=self._laco, name="anuncio-rede", daemon=True)
        self._thread.start()
        return True

    def parar(self) -> None:
        self._parar.set()
        self._desfazer()

    def _registrar(self, ip: str) -> None:
        from zeroconf import ServiceInfo, Zeroconf

        self._desfazer()
        self._info = ServiceInfo(
            TIPO,
            nome_do_servico(self.nome_pc),
            addresses=[socket.inet_aton(ip)],
            port=self.porta,
            properties={"id": self.servidor_id, "nome": self.nome_pc[:60], "versao": "1"},
            server=f"smarthome-{self.servidor_id[:8]}.local.",
        )
        # Zeroconf novo a cada troca de rede. Só na interface da rede do celular: no Windows,
        # adaptadores virtuais (VirtualBox, Hyper-V, Topaz Loopback, VPN) atrapalham o mDNS.
        try:
            self._zc = Zeroconf(interfaces=[ip])
        except OSError:
            self._zc = Zeroconf()
        self._zc.register_service(self._info, allow_name_change=True)
        self.ip_anunciado = ip
        log.info("Servidor anunciado na rede em %s:%s", ip, self.porta)

    def _desfazer(self) -> None:
        if self._zc is not None:
            try:
                if self._info is not None:
                    self._zc.unregister_service(self._info)
                self._zc.close()
            except Exception:  # noqa: BLE001
                pass
        self._zc = None
        self._info = None

    def _laco(self) -> None:
        while not self._parar.is_set():
            ip = ip_da_rede()
            if ip != "127.0.0.1" and ip != self.ip_anunciado:
                try:
                    self._registrar(ip)
                except Exception as e:  # noqa: BLE001 - rede instável: tenta de novo depois
                    log.warning("Falha ao anunciar o servidor: %s", e)
                    self.ip_anunciado = None
            self._parar.wait(INTERVALO_S)
