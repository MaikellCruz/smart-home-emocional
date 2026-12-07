"""Home Assistant e clima simulados, para testar sem rede e sem aparelhos."""

from __future__ import annotations

import copy
import threading
import time
from typing import Any

from app.atuadores.erros import ErroHomeAssistant


def estado_luz(state="on", brightness=145, kelvin=3809):
    return {
        "entity_id": "light.x",
        "state": state,
        "attributes": {
            "supported_color_modes": ["color_temp", "hs"],
            "color_mode": "color_temp",
            "brightness": brightness,
            "color_temp_kelvin": kelvin,
            "hs_color": [26.9, 38.4],
        },
    }


def estado_ar(state="off", temperature=25.0):
    return {
        "entity_id": "climate.x",
        "state": state,
        "attributes": {"hvac_modes": ["off", "dry", "cool", "auto", "fan_only"],
                       "temperature": temperature},
    }


class HASimulado:
    """Imita a API REST do Home Assistant para light.*, climate.* e notify.*.

    - `falhar`: entity_ids que respondem com erro;
    - `atraso_s`: atraso por chamada (para testar tempo limite);
    - `chamadas`: registro de todas as chamadas de serviço.
    """

    def __init__(self) -> None:
        self.estados: dict[str, dict[str, Any]] = {}
        self.falhar: set[str] = set()
        self.atraso_s = 0.0
        self.chamadas: list[tuple[str, str, dict[str, Any]]] = []
        self._trava = threading.Lock()

    def _estado(self, entity_id: str) -> dict[str, Any]:
        if entity_id not in self.estados:
            if entity_id.startswith("light."):
                self.estados[entity_id] = estado_luz()
            elif entity_id.startswith("climate."):
                self.estados[entity_id] = estado_ar()
            else:
                self.estados[entity_id] = {"entity_id": entity_id, "state": "ok",
                                           "attributes": {}}
        return self.estados[entity_id]

    def _verificar(self, entity_id: str) -> None:
        if self.atraso_s:
            time.sleep(self.atraso_s)
        if entity_id in self.falhar:
            raise ErroHomeAssistant("dispositivo indisponível")

    def verificar(self) -> None:
        if "api" in self.falhar:
            raise ErroHomeAssistant("Home Assistant inacessível")

    def listar_estados(self) -> list[dict[str, Any]]:
        self.verificar()
        with self._trava:
            return [dict(copy.deepcopy(e), entity_id=eid) for eid, e in self.estados.items()]

    def obter_estado(self, entity_id: str) -> dict[str, Any]:
        self._verificar(entity_id)
        with self._trava:
            return copy.deepcopy(self._estado(entity_id))

    def chamar_servico(self, dominio: str, servico: str, dados: dict[str, Any]) -> None:
        eid = dados["entity_id"]
        if (dominio, servico) == ("homeassistant", "update_entity"):
            self._verificar(eid)
            with self._trava:
                self.chamadas.append((dominio, servico, dict(dados)))
            return  # só pede para reler a nuvem; o estado simulado já está atualizado
        self._verificar(eid)
        with self._trava:
            self.chamadas.append((dominio, servico, dict(dados)))
            e = self._estado(eid)
            a = e["attributes"]
            if (dominio, servico) == ("light", "turn_off"):
                e["state"] = "off"
            elif (dominio, servico) == ("light", "turn_on") and "flash" in dados:
                pass  # piscar para identificar a lâmpada não muda o estado
            elif (dominio, servico) == ("light", "turn_on"):
                e["state"] = "on"
                if "brightness_pct" in dados:
                    a["brightness"] = round(dados["brightness_pct"] * 2.55)
                if "brightness" in dados:
                    a["brightness"] = dados["brightness"]
                if "color_temp_kelvin" in dados:
                    a["color_mode"], a["color_temp_kelvin"] = "color_temp", dados["color_temp_kelvin"]
                if "hs_color" in dados or "rgb_color" in dados:
                    a["color_mode"], a["color_temp_kelvin"] = "hs", None
            elif (dominio, servico) == ("climate", "set_hvac_mode"):
                e["state"] = dados["hvac_mode"]
            elif (dominio, servico) == ("climate", "set_temperature"):
                a["temperature"] = dados["temperature"]


class ClimaSimulado:
    def __init__(self, temperatura: float | None = 25.0) -> None:
        self.temperatura = temperatura

    def temperatura_atual(self) -> float:
        if self.temperatura is None:
            from app.clima.erros import ErroClima

            raise ErroClima("falha simulada")
        return self.temperatura
