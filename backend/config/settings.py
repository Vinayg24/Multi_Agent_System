from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_env_files() -> List[str]:
    locations = [
        Path(__file__).parent.parent.parent / ".env",
        Path("../.env"),
        Path(".env"),
        Path(__file__).parent.parent / ".env",
        Path(__file__).parent.parent / ".env.local",
        Path(".env.local"),
    ]
    existing = []
    for loc in locations:
        if loc.exists():
            abs_path = str(loc.absolute())
            if abs_path not in existing:
                print(f"Loading env from: {abs_path}")
                existing.append(abs_path)
    if not existing:
        print("WARNING: No .env file found")
        existing.append(".env")
    return existing


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=find_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Database
    POSTGRES_DB: str = ""
    POSTGRES_USER: str = ""
    POSTGRES_PASSWORD: str = ""
    DATABASE_URL: str = "postgresql+asyncpg://hellohospital:hellohospital123@localhost:5432/hellohospital"

    # Redis
    REDIS_CLUSTER_NODES: str = Field(default="redis://redis:6379")
    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""
    CELERY_TASK_ALWAYS_EAGER: bool = True


    # AI APIs
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""
    GROQ_API_KEY: str = ""

    # Model Control
    USE_FREE_MODELS: bool = True

    # JWT
    JWT_SECRET_KEY: str = "your-secret-key-change-in-production-min-32-chars-long"
    JWT_PRIVATE_KEY: str = ""
    JWT_PUBLIC_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 8

    # App
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    # ChromaDB
    CHROMADB_HOST: str = "chromadb"
    CHROMADB_PORT: int = 8000

    # Observability
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    OTEL_EXPORTER_ENDPOINT: str = ""

    # Alerts
    SLACK_WEBHOOK_URL: str = ""
    COMPLIANCE_EMAIL: str = ""

    # Cost
    DEFAULT_MONTHLY_COST_CAP_USD: float = 100.00
    MAX_TOKENS_PER_AGENT_CALL: int = 4000

    # n8n Publishing Webhooks
    N8N_PUBLISH_WEBHOOK_URL: str = "http://localhost:5678/webhook/hellohospital-publish"
    N8N_BASE_URL: str = "http://localhost:5678"
    N8N_API_KEY: str = ""
    FASTAPI_INTERNAL_URL: str = "http://localhost:8000"
    PUBLISH_CALLBACK_SECRET: str = "hellohospital-callback-secret-2024"

    # n8n (legacy)
    N8N_WEBHOOK_SECRET: str = ""

    # Social Media Platform Credentials
    LINKEDIN_CLIENT_ID: str = ""
    LINKEDIN_CLIENT_SECRET: str = ""
    LINKEDIN_REDIRECT_URI: str = "http://localhost:8000/api/v1/integrations/linkedin/callback"
    LINKEDIN_ACCESS_TOKEN: str = ""
    LINKEDIN_ORGANIZATION_ID: str = ""

    INSTAGRAM_USER_ID: str = ""
    INSTAGRAM_ACCESS_TOKEN: str = ""
    INSTAGRAM_BUSINESS_ACCOUNT_ID: str = ""

    FACEBOOK_PAGE_ID: str = ""
    FACEBOOK_ACCESS_TOKEN: str = ""
    FACEBOOK_PAGE_ACCESS_TOKEN: str = ""
    FACEBOOK_APP_ID: str = ""
    FACEBOOK_APP_SECRET: str = ""

    TWITTER_API_KEY: str = ""
    TWITTER_API_SECRET: str = ""
    TWITTER_ACCESS_TOKEN: str = ""
    TWITTER_ACCESS_TOKEN_SECRET: str = ""
    TWITTER_BEARER_TOKEN: str = ""

    GOOGLE_DRIVE_CREDENTIALS: str = ""
    GOOGLE_DRIVE_FOLDER_ID: str = ""

    @property
    def redis_nodes_list(self) -> List[str]:
        """Parse comma-separated Redis cluster nodes into a list."""
        return [node.strip() for node in self.REDIS_CLUSTER_NODES.split(",")]

    @property
    def openai_api_key(self) -> str:
        """Get OpenAI API key, handling empty string for optional field."""
        return self.OPENAI_API_KEY or ""

    @property
    def anthropic_api_key(self) -> str:
        """Get Anthropic API key, handling empty string for optional field."""
        return self.ANTHROPIC_API_KEY or ""

    @property
    def google_api_key(self) -> str:
        """Get Google API key, handling empty string for optional field."""
        return self.GOOGLE_API_KEY or ""

    @property
    def groq_api_key(self) -> str:
        """Get Groq API key, handling empty string for optional field."""
        return self.GROQ_API_KEY or ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.DATABASE_URL.startswith("postgresql://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgres://", "postgresql+asyncpg://", 1)


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
