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
    resend_api_key: str = ""
    notification_from_email: str = "ExamPrep Kenya <notifications@examprep.co.ke>"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_api_version: str = "v22.0"
    whatsapp_application_received_template: str = "school_application_received"
    whatsapp_application_approved_template: str = "school_application_approved"
    public_app_url: str = "https://examprep-web-eight.vercel.app"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

settings = Settings()
