"""
Réglages du backend, lus dans le fichier backend/.env (jamais envoyé sur GitHub).
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"   # backend/.env


class Settings(BaseSettings):
    # Clé qui signe les badges (jetons) du staff. À garder secrète.
    secret_key: str = "cle-de-developpement-a-changer-avant-mise-en-ligne"
    # Durée de validité d'un badge, en heures
    token_expire_hours: int = 8

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")


settings = Settings()