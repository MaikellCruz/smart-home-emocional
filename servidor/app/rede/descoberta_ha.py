"""Procura o Home Assistant na rede local (mDNS / Zeroconf, serviço _home-assistant._tcp).

O Home Assistant se anuncia com o "uuid" da instalação (identificador fixo). O servidor guarda
esse uuid: se o IP do Home Assistant mudar (troca de rede), acha o mesmo de novo.
"""

from __future__ import annotations

import ipaddress
import logging
import time
from dataclasses import dataclass
from typing import Protocol

log = logging.getLogger(__name__)

TIPO_HA = "_home-assistant._tcp.local."


@dataclass(frozen=True)
class HAEncontrado:
    uuid: str
    nome: str
    url: str
    versao: str
    host: str


class ProcuradorHA(Protocol):
    def procurar(self, tempo_s: float = 3.0) -> list[HAEncontrado]: ...


def montar_url(ip: str, porta: int) -> str:
    host = f"[{ip}]" if ":" in ip else ip
    return f"http://{host}" if porta == 80 else f"http://{host}:{porta}"


def _texto(props: dict, chave: str) -> str:
    v = props.get(chave.encode()) if props else None
    return v.decode("utf-8", "ignore") if isinstance(v, bytes) else (v or "")


class ProcuradorZeroconf:
    """Implementação real (biblioteca zeroconf). Sem a biblioteca, não acha nada."""

    def procurar(self, tempo_s: float = 3.0) -> list[HAEncontrado]:
        try:
            from zeroconf import ServiceBrowser, Zeroconf
        except ImportError:
            log.warning("Biblioteca zeroconf ausente: rode pip install -r requirements.txt")
            return []
        nomes: set[str] = set()

        class Ouvinte:
            def add_service(self, zc, tipo, nome):
                nomes.add(nome)

            def update_service(self, zc, tipo, nome):
                nomes.add(nome)

            def remove_service(self, zc, tipo, nome):
                pass

        zc = Zeroconf()
        try:
            ServiceBrowser(zc, TIPO_HA, Ouvinte())
            time.sleep(tempo_s)
            achados: list[HAEncontrado] = []
            for nome in sorted(nomes):
                info = zc.get_service_info(TIPO_HA, nome, timeout=1500)
                if info is None:
                    continue
                ips = [a for a in info.parsed_addresses()
                       if isinstance(ipaddress.ip_address(a), ipaddress.IPv4Address)]
                if not ips or not info.port:
                    continue
                props = info.properties or {}
                achados.append(HAEncontrado(
                    uuid=_texto(props, "uuid"),
                    nome=_texto(props, "location_name") or nome.split(".")[0],
                    url=montar_url(ips[0], info.port),
                    versao=_texto(props, "version"),
                    host=ips[0],
                ))
            return achados
        finally:
            zc.close()
