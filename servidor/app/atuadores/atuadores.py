"""Atuadores (padrão Adaptador; Figura 15 do TCC).

Cada atuador sabe executar uma ação, capturar o estado do aparelho (snapshot),
restaurá-lo e dizer se o aparelho ainda está como o sistema deixou
(para não desfazer uma alteração manual do usuário).
"""

from __future__ import annotations

from typing import Any, Protocol

from app.atuadores.interface import ClienteHA


class Atuador(Protocol):
    tipo: str

    def executar(self, parametros: dict[str, Any]) -> None: ...

    def capturar_estado(self) -> dict[str, Any]: ...

    def restaurar(self, snapshot: dict[str, Any]) -> None: ...

    def corresponde(self, estado: dict[str, Any], parametros: dict[str, Any]) -> bool: ...


class AtuadorLuz:
    """Lâmpada (light.*). Luz quente com brilho reduzido."""

    tipo = "LUZ"
    RGB_QUENTE = [255, 147, 41]  # usado se a lâmpada não tiver temperatura de cor

    def __init__(self, cliente: ClienteHA, entity_id: str) -> None:
        self.cliente = cliente
        self.entity_id = entity_id

    def executar(self, parametros: dict[str, Any]) -> None:
        atual = self.cliente.obter_estado(self.entity_id)
        modos = atual.get("attributes", {}).get("supported_color_modes") or []
        dados: dict[str, Any] = {
            "entity_id": self.entity_id,
            "brightness_pct": parametros["brilho_pct"],
        }
        if "color_temp" in modos:
            dados["color_temp_kelvin"] = parametros["temperatura_cor_k"]
        else:
            dados["rgb_color"] = self.RGB_QUENTE
        self.cliente.chamar_servico("light", "turn_on", dados)

    def capturar_estado(self) -> dict[str, Any]:
        e = self.cliente.obter_estado(self.entity_id)
        a = e.get("attributes", {})
        return {
            "state": e.get("state"),
            "brightness": a.get("brightness"),
            "color_mode": a.get("color_mode"),
            "color_temp_kelvin": a.get("color_temp_kelvin"),
            "hs_color": a.get("hs_color"),
        }

    def restaurar(self, snapshot: dict[str, Any]) -> None:
        if snapshot.get("state") == "off":
            self.cliente.chamar_servico("light", "turn_off", {"entity_id": self.entity_id})
            return
        dados: dict[str, Any] = {"entity_id": self.entity_id}
        if snapshot.get("brightness") is not None:
            dados["brightness"] = snapshot["brightness"]
        if snapshot.get("color_mode") == "color_temp" and snapshot.get("color_temp_kelvin"):
            dados["color_temp_kelvin"] = snapshot["color_temp_kelvin"]
        elif snapshot.get("hs_color"):
            dados["hs_color"] = snapshot["hs_color"]
        self.cliente.chamar_servico("light", "turn_on", dados)

    def corresponde(self, estado: dict[str, Any], parametros: dict[str, Any]) -> bool:
        if estado.get("state") != "on":
            return False
        brilho = estado.get("brightness")
        if brilho is not None and abs(brilho - round(parametros["brilho_pct"] * 2.55)) > 15:
            return False
        k = estado.get("color_temp_kelvin")
        if estado.get("color_mode") == "color_temp" and k is not None:
            return abs(k - parametros["temperatura_cor_k"]) <= 300
        return True


class AtuadorArCondicionado:
    """Ar-condicionado (climate.*). Modo frio e temperatura alvo."""

    tipo = "AR"

    def __init__(self, cliente: ClienteHA, entity_id: str) -> None:
        self.cliente = cliente
        self.entity_id = entity_id

    def executar(self, parametros: dict[str, Any]) -> None:
        self.cliente.chamar_servico(
            "climate", "set_hvac_mode",
            {"entity_id": self.entity_id, "hvac_mode": parametros["modo"]},
        )
        self.cliente.chamar_servico(
            "climate", "set_temperature",
            {"entity_id": self.entity_id, "temperature": parametros["temperatura"]},
        )

    def capturar_estado(self) -> dict[str, Any]:
        e = self.cliente.obter_estado(self.entity_id)
        return {"state": e.get("state"), "temperature": e.get("attributes", {}).get("temperature")}

    def restaurar(self, snapshot: dict[str, Any]) -> None:
        modo = snapshot.get("state")
        self.cliente.chamar_servico(
            "climate", "set_hvac_mode", {"entity_id": self.entity_id, "hvac_mode": modo}
        )
        if modo != "off" and snapshot.get("temperature") is not None:
            self.cliente.chamar_servico(
                "climate", "set_temperature",
                {"entity_id": self.entity_id, "temperature": snapshot["temperature"]},
            )

    def corresponde(self, estado: dict[str, Any], parametros: dict[str, Any]) -> bool:
        if estado.get("state") != parametros["modo"]:
            return False
        t = estado.get("temperature")
        return t is None or abs(float(t) - float(parametros["temperatura"])) < 0.6


class AtuadorVoz:
    """Aviso falado no Echo Dot pela integração oficial Alexa Devices.

    VERIFICAR quando a integração for adicionada: nome da entidade notify.* e se o
    serviço notify.send_message aceita {"entity_id", "message"} nessa integração.
    """

    tipo = "VOZ"

    def __init__(self, cliente: ClienteHA, entity_id: str) -> None:
        self.cliente = cliente
        self.entity_id = entity_id

    def executar(self, parametros: dict[str, Any]) -> None:
        self.cliente.chamar_servico(
            "notify", "send_message",
            {"entity_id": self.entity_id, "message": parametros["mensagem"]},
        )

    def capturar_estado(self) -> dict[str, Any]:
        return {}  # aviso falado não deixa estado a restaurar

    def restaurar(self, snapshot: dict[str, Any]) -> None:
        return None

    def corresponde(self, estado: dict[str, Any], parametros: dict[str, Any]) -> bool:
        return True


def criar_atuador(tipo: str, cliente: ClienteHA, entity_id: str) -> Atuador | None:
    classes = {"LUZ": AtuadorLuz, "AR": AtuadorArCondicionado, "VOZ": AtuadorVoz}
    classe = classes.get(tipo)
    return classe(cliente, entity_id) if classe else None
