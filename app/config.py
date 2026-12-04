from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "OJ's Connect"
    secret_key: str = "local-development-only-change-me"
    access_token_expire_minutes: int = 60
    database_url: str = "sqlite:///./marketplace.db"
    cors_origins: str = "http://localhost:8000"
    paystack_secret_key: str = ""
    flutterwave_secret_key: str = ""
    base_url: str = "http://localhost:8000"
    environment: str = "development"
    delivery_fee: float = 0.0
    max_upload_limit: int = 5

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode='before')
    def check_secret_key(cls, values):
        if values.get('secret_key') == "local-development-only-change-me" and values.get('ENV') == 'production':
            raise ValueError("In production, the secret key must not be the default development value.")
        return values

    @model_validator(mode="after")
    def validate_production_secret(self):
        if self.environment.lower() == "production":
            if self.secret_key == "local-development-only-change-me" or len(self.secret_key) < 32:
                raise ValueError("Production SECRET_KEY must contain at least 32 characters")
            if not self.base_url.lower().startswith("https://"):
                raise ValueError("Production BASE_URL must use HTTPS")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Production DATABASE_URL must use PostgreSQL with the psycopg driver")
            if not self.paystack_secret_key and not self.flutterwave_secret_key:
                raise ValueError("Configure at least one production payment provider secret")
            origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
            if not origins or "*" in origins:
                raise ValueError("Production CORS_ORIGINS must list explicit trusted origins")
            if any("localhost" in origin or "127.0.0.1" in origin for origin in origins):
                raise ValueError("Production CORS_ORIGINS must not include local development origins")
            if any(not origin.lower().startswith("https://") for origin in origins):
                raise ValueError("Production CORS_ORIGINS must use HTTPS")
        return self

settings = Settings()
