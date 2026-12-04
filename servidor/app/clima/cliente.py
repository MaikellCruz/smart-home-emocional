"""ClienteClima: temperatura externa atual pela API pública Open-Meteo (sem chave).

GET https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&current=temperature_2m
→ {"current": {"temperature_2m": 31.2, ...}, ...}
"""

from __future__ import annotations

import httpx

from app.clima.erros import ErroClima


class ClienteClima:
    URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, latitude: float, longitude: float, timeout_s: float = 5.0) -> None:
        self.latitude = latitude
        self.longitude = longitude
        self.timeout_s = timeout_s

    def temperatura_atual(self) -> float:
        try:
            r = httpx.get(
                self.URL,
                params={
                    "latitude": self.latitude,
                    "longitude": self.longitude,
                    "current": "temperature_2m",
                },
                timeout=self.timeout_s,
            )
            r.raise_for_status()
            return float(r.json()["current"]["temperature_2m"])
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
            raise ErroClima(f"falha ao consultar o clima: {e}") from e
