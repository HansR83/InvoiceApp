"""Application settings. Every value comes from the environment / .env file."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Boekhouding"
    environment: str = "production"  # production | development | test

    database_url: str = "postgresql+psycopg://invoiceapp:invoiceapp@db:5432/invoiceapp"

    # Secret used for CSRF/HMAC. Must be long and random in production.
    secret_key: str = Field(default="change-me", min_length=8)

    # Initial admin, created on first start when the users table is empty.
    admin_email: str | None = None
    admin_password: str | None = None

    # Sessions
    session_cookie_name: str = "ia_session"
    csrf_cookie_name: str = "ia_csrf"
    session_ttl_minutes: int = 8 * 60          # absolute lifetime
    session_idle_minutes: int = 60             # sliding idle timeout
    cookie_secure: bool = True                 # set False only for local http dev

    # Login protection
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    login_rate_limit_per_minute: int = 10      # per client IP

    # CORS: comma separated list of allowed origins. Empty = same-origin only.
    cors_origins: str = ""

    # Public base URL, used in password reset links
    public_url: str = "http://localhost:8080"

    # SMTP (optional)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True

    password_reset_ttl_minutes: int = 60
    timezone: str = "Europe/Amsterdam"

    # Uploads live outside the web root, on a docker volume
    upload_dir: str = "/data/uploads"
    max_upload_mb: int = 20

    # EU VAT ID check against the VIES service (optional)
    vies_enabled: bool = True
    vies_url: str = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{country}/vat/{number}"

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
