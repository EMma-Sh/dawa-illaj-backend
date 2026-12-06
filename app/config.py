from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    jwt_expire_minutes: int = 1440
    jwt_algorithm: str = "HS256"
    cors_origins: str = (
        "https://mera-ilaj-hub-avgu.vercel.app,"
        "https://mera-ilaj-hub-avgu-o3axlgau-emma-shs-projects.vercel.app,"
        "https://mera-ilaj-hub.vercel.app,"
        "https://mera-ilaj-hub.lovable.app,"
        "http://localhost:8080,"
        "http://127.0.0.1:8080"
    )  # comma se alag; Railway ke CORS_ORIGINS variable se override ho jata hai

    @field_validator("database_url", mode="before")
    @classmethod
    def clean_database_url(cls, v):
        if isinstance(v, str):
            v = v.strip().strip('"').strip("'")
            if v.startswith("postgres://"):
                v = v.replace("postgres://", "postgresql+psycopg://", 1)
            elif v.startswith("postgresql://"):
                v = v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

settings = Settings()  # type: ignore