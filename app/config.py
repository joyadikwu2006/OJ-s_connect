from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "OJ's Connect"
    secret_key: str = "local-development-only-change-me"
    access_token_expire_minutes: int = 60
    database_url: str = "sqlite:///./marketplace.db"
    cors_origins: str = "http://localhost:8000"
    paystack_secret_key: str = ""
    flutterwave_secret_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
