from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables."""

    database_url: str = ""
    app_env: str = "local"
    pr_number: int | None = None
    commit_sha: str = "dev"


settings = Settings()
