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
        if self.environment.lower() == "production" and self.secret_key == "local-development-only-change-me":
            raise ValueError("A strong SECRET_KEY is required in production")
        return self

settings = Settings()
