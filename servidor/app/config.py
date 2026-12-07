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

    # Home Assistant (etapa 3). Sem HA_URL/HA_TOKEN as ações ficam como FALHA registrada.
    ha_url: str | None = None
    ha_token: str | None = None
    ha_timeout_s: float = 10.0
    # entity_id de cada aparelho (gravados na tabela DISPOSITIVO ao iniciar; vazio = sem aparelho)
    ha_entidade_luz: str | None = None
    ha_entidade_ar: str | None = None
    ha_entidade_voz: str | None = None

    # Etapa 4
    # Retenção das amostras brutas (as AVALIACAO agregadas são mantidas).
    retencao_dias: int = 30
    # Liga os endpoints /v1/demo/* (só para demonstração; deixe false no uso normal).
    modo_demonstracao: bool = False

    # Login (etapa 9). ID de cliente Web do Google (Google Cloud Console), usado para
    # conferir o token na recuperação de senha com o Google. Vazio = opção desligada.
    google_client_id: str = ""
    # Dias sem uso até a sessão do app expirar.
    sessao_dias: int = 30

    # Etapa 10 (rede e modo offline)
    # Amostras que chegam atrasadas (o celular ficou sem servidor) só vão para o histórico:
    # a casa só age se a janela avaliada terminou há no máximo isso. 0 = sem limite.
    atraso_max_acao_min: int = 30
    # Anunciar o servidor na rede (mDNS) e reencontrar o Home Assistant quando o IP mudar.
    anunciar_na_rede: bool = True
    porta: int = 8000

    # Clima (Open-Meteo). Padrão: centro de Jataí-GO (não é o endereço da casa).
    latitude: float = -17.88
    longitude: float = -51.72


@lru_cache
def obter_config() -> Settings:
    return Settings()
