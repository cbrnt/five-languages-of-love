from __future__ import annotations
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    bot_token: str = ""
    anthropic_api_key: str = ""
    database_url: str = ""
    redis_url: str = ""
    webhook_url: str = ""
    webhook_secret: str = ""

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)


config = Config()
