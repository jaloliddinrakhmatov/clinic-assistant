"""Application settings, read from environment variables or a .env file.

Every integration is optional: leave its variables empty and the app still runs,
it just skips that integration. This keeps local development and the demo simple.
"""

import hashlib
import os
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ENV_FILE="" turns the .env file off (the tests do this).
    model_config = SettingsConfigDict(
        env_file=os.environ.get("ENV_FILE", ".env") or None,
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
    )

    # --- Core ---------------------------------------------------------------
    app_name: str = "VIVAMED Assistant (demo)"
    clinic_name: str = "VIVAMED CENTER"
    public_url: str = "http://localhost:8000"  # HTTPS URL Telegram can reach
    database_url: str = "sqlite+aiosqlite:///./clinic.db"
    timezone: str = "Asia/Tashkent"
    currency: str = "UZS"

    # --- Telegram -----------------------------------------------------------
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""  # optional; derived from the token when empty
    telegram_mode: str = "webhook"  # "webhook" (server) or "polling" (local dev)
    admin_chat_id: int | None = None  # where new-booking alerts go
    init_data_max_age_seconds: int = 24 * 3600
    # Local testing in a normal browser, outside Telegram: requests without
    # Telegram init data act as a fake user. Never enable this in production.
    dev_allow_browser: bool = False

    # --- Claude (Anthropic API). When the key is set, Claude answers. --------
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"  # low | medium | high
    anthropic_timeout_seconds: float = 60.0

    # --- Or any OpenAI-compatible API (used when no Anthropic key) ----------
    # OpenAI:  https://api.openai.com/v1
    # Gemini:  https://generativelanguage.googleapis.com/v1beta/openai/
    # Groq:    https://api.groq.com/openai/v1
    # Ollama on your own server: http://ollama:11434/v1  (api key: "ollama")
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 30.0

    # --- Meta (Pixel in the Mini App + Conversions API on the server) --------
    meta_pixel_id: str = ""
    meta_access_token: str = ""
    meta_api_version: str = "v24.0"
    meta_test_event_code: str = ""  # from Events Manager > Test events

    # --- Google Tag Manager -------------------------------------------------
    gtm_id: str = ""

    # --- Odoo CRM (JSON-RPC) ------------------------------------------------
    odoo_url: str = ""
    odoo_db: str = ""
    odoo_login: str = ""
    odoo_api_key: str = ""

    # --- Outbound webhook (n8n, Make, Zapier, ...) --------------------------
    automation_webhook_url: str = ""
    automation_webhook_secret: str = ""

    # --- Admin dashboard ----------------------------------------------------
    admin_username: str = "admin"
    admin_password: str = "change-me"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token)

    @property
    def webhook_secret(self) -> str:
        """Secret Telegram sends with each webhook call; derived from the token if not set."""
        if self.telegram_webhook_secret:
            return self.telegram_webhook_secret
        return hashlib.sha256(f"webhook:{self.telegram_bot_token}".encode()).hexdigest()[:48]

    @property
    def llm_provider(self) -> str | None:
        if self.anthropic_api_key:
            return "anthropic"
        if self.llm_base_url and self.llm_model:
            return "openai_compatible"
        return None

    @property
    def llm_enabled(self) -> bool:
        return self.llm_provider is not None

    @property
    def meta_capi_enabled(self) -> bool:
        return bool(self.meta_pixel_id and self.meta_access_token)

    @property
    def odoo_enabled(self) -> bool:
        return bool(self.odoo_url and self.odoo_db and self.odoo_login and self.odoo_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
