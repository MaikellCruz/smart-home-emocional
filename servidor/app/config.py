"""Configuração do servidor, lida do arquivo .env (nunca versionado)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# O .env fica na pasta "servidor", ao lado de "app".
ARQUIVO_ENV = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ARQUIVO_ENV, env_file_encoding="utf-8", extra="ignore"
    )

    # Ex.: postgresql+psycopg://smarthome:SENHA@localhost:5432/smarthome
    database_url: str
    # Banco usado só pelos testes automáticos (é apagado a cada teste).
    database_url_teste: str | None = None
    # Token que o aplicativo envia no cabeçalho Authorization: Bearer <token>.
    api_token: str = Field(min_length=16)
    # Tolerância para amostras com horário no futuro (relógio do celular adiantado).
    tolerancia_futuro_min: int = 5


@lru_cache
def obter_config() -> Settings:
    return Settings()
