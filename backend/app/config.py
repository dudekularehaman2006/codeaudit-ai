from pathlib import Path  # Cross-platform filesystem path handling
from pydantic_settings import BaseSettings, SettingsConfigDict  # Loads & validates typed settings from .env


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env."""

    # Configure pydantic-settings to read backend/.env and ignore unrelated OS env variables
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: str = ""  # Groq API key used by LangChain ChatGroq
    groq_model: str = "openai/gpt-oss-120b"  # Default active Groq chat model

    database_url: str = "sqlite:///./codeaudit.db"  # Local SQLite fallback or Supabase Postgres URI

    supabase_url: str = ""  # Supabase project URL
    supabase_anon_key: str = ""  # Supabase public anon key
    supabase_jwt_secret: str = ""  # Secret used to verify Supabase Bearer JWTs

    demo_mode: bool = True  # Allows anonymous/demo usage without mandatory login
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"  # Allowed frontend origins
    cache_dir: str = "./.audit_cache"  # Folder storing per-scan FAISS vector indexes

    @property
    def normalized_database_url(self) -> str:
        """Convert legacy postgres:// URIs into SQLAlchemy-compatible postgresql://."""
        url = self.database_url.strip()  # Remove accidental whitespace around URI
        if url.startswith("postgres://"):  # Heroku/some providers emit postgres://
            return "postgresql://" + url[len("postgres://") :]  # Replace prefix for SQLAlchemy 2.0
        return url  # Return normalized database connection string

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS_ORIGINS env string into a clean list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sample_repo_path(self) -> Path:
        """Locate built-in Root Mind Exemplar repo in both local dev and Docker layouts."""
        backend_dir = Path(__file__).resolve().parents[1]  # Resolves to <project>/backend
        candidate_root = backend_dir.parent / "sample_repos" / "root_mind_exemplar"  # Local repo layout
        if candidate_root.exists():  # Prefer local relative path when present
            return candidate_root
        return Path("/app/sample_repos/root_mind_exemplar")  # Docker container fallback path


settings = Settings()  # Singleton settings instance imported across backend modules
