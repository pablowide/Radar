"""Configuración central. Todo valor sensible se lee de variables de entorno o de `.env`
(que nunca se versiona). Ver `.env.example`."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="WR_", extra="ignore")

    # Servidor: por defecto solo escucha en la máquina local.
    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = ROOT / "data"
    backup_dir: Path = ROOT / "backups"
    log_dir: Path = ROOT / "logs"
    database_url: str = ""  # vacío => sqlite en data_dir/wide_radar.db

    # Seguridad
    secret_key: str = ""  # si queda vacío se genera y guarda en data/.secret
    session_hours: int = 12
    admin_user: str = "admin"
    admin_password: str = ""  # solo para crear el primer usuario

    # Publicación en internet (servidor). En modo local todo esto queda apagado.
    public_mode: bool = False  # True detrás de HTTPS (Caddy): desactiva /auth/setup y fuerza cookies seguras
    public_url: str = ""  # p. ej. https://radar.widecreative.ai (se usa en los enlaces de los emails)
    forwarded_allow_ips: str = "127.0.0.1"  # proxy de confianza para tomar la IP real del cliente
    registration_enabled: bool = True
    allowed_email_domains: str = "widecreative.ai"  # separados por coma
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    # Red y cortesía con las fuentes
    user_agent: str = "WideRadar/1.0 (+uso interno; investigacion comercial B2B; respeta robots.txt)"
    http_timeout: float = 30.0
    max_download_bytes: int = 15 * 1024 * 1024
    per_domain_min_interval: float = 2.0
    max_retries: int = 3

    # IA local (opcional)
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    ollama_enabled: bool = True
    ollama_timeout: float = 120.0

    # Conectores opcionales
    searxng_url: str = "http://localhost:8080"
    hunter_api_key: str = ""
    hunter_monthly_budget: int = 50
    inegi_denue_token: str = ""
    mercadopublico_ticket: str = ""

    # Planificador
    scheduler_enabled: bool = True

    @property
    def email_domains(self) -> list[str]:
        return [d.strip().lower().lstrip("@") for d in self.allowed_email_domains.split(",") if d.strip()]

    @property
    def smtp_ready(self) -> bool:
        return bool(self.smtp_host and (self.smtp_from or self.smtp_user))

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(self.data_dir / 'wide_radar.db').as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
