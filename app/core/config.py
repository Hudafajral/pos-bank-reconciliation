from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from typing import List

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Sales Validator"
    ENV: str = "dev"
    SECRET_KEY: str = Field(default="CHANGE_ME")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7

    DATABASE_URL: str = "sqlite:///./dev.db"

    STORAGE_DIR: str = "./storage"
    PDF_DIR: str = "./storage/pdf"
    TRANSFERS_DIR: str = "./storage/transfers"

    TESSERACT_CMD: str = ""

    SEED_ADMIN_USERNAME: str = "admin"
    SEED_ADMIN_PASSWORD: str = "admin123"
    SEED_ADMIN_EMAIL: str = "admin@example.com"

    CORS_ORIGINS: str = "http://localhost:8080"

    @property
    def cors_origins_list(self) -> List[str]:
        return [x.strip() for x in self.CORS_ORIGINS.split(",") if x.strip()]

settings = Settings()
