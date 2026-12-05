from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "ExamPrep Kenya API"
    environment: str = "development"
    database_url: str = "sqlite:///./examprep_dev.db"
    jwt_secret: str = "development-only-change-this-secret-before-deployment"
    access_token_minutes: int = 60
    cors_origins: str = "http://localhost:3000"
    payhero_basic_token: str = ""
    payhero_channel_id: int = 0
    payhero_callback_token: str = ""
    payhero_public_base_url: str = ""
    payhero_api_base_url: str = "https://backend.payhero.co.ke"
    supabase_url: str = ""
    supabase_secret_key: str = Field(default="", validation_alias=AliasChoices("SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_ROLE_KEY"))
    supabase_storage_bucket: str = "examprep-files"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

settings = Settings()
