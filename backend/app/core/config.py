"""
Application Configuration and Settings (Pydantic Settings)
"""

import json
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Public placeholder values that must never protect a real deployment.
INSECURE_DEFAULTS: dict[str, str] = {
    "JWT_SECRET": "default-dev-secret-key-must-be-replaced-with-64-random-bytes-in-prod-environment",
    "ENCRYPTION_KEY": "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=",
    "ADMIN_PASSWORD": "AdminPassword123!",
    "GITHUB_WEBHOOK_SECRET": "webhooksecret",
    "MONGO_ROOT_PASSWORD": "rootpassword",
    "MONGO_APP_PASSWORD": "apppassword",
}

LLM_PROVIDERS = (
    "gemini",
    "anthropic",
    "openai",
    "groq",
    "openrouter",
    "ollama",
    "openai_compatible",
    "fake",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @model_validator(mode="before")
    @classmethod
    def clean_env_values(cls, data: Any) -> Any:
        if isinstance(data, dict):
            cleaned = {}
            for k, v in data.items():
                if isinstance(v, str):
                    val = v.strip()
                    # Strip inline comments (e.g. "value # comment" or " # comment")
                    if " #" in val:
                        val = val.split(" #", 1)[0].strip()
                    if val.startswith("#") or val == "":
                        # Omit empty or pure comment values so Pydantic defaults apply
                        continue
                    cleaned[k] = val
                else:
                    cleaned[k] = v
            return cleaned
        return data

    # ---------- General ----------
    ENVIRONMENT: str = Field(default="development")
    APP_NAME: str = Field(default="RepoGPT")
    APP_BASE_URL: str = Field(default="http://localhost:5173")
    LOG_LEVEL: str = Field(default="INFO")
    LOG_FORMAT: str = Field(default="console")
    CORS_ORIGINS: str = Field(default="http://localhost:5173")
    ALLOW_REGISTRATION: bool = Field(default=True)
    FEATURE_PR_REVIEW: bool = Field(default=True)
    EXPOSE_API_DOCS: bool = Field(default=True)

    # ---------- Security ----------
    JWT_SECRET: str = Field(
        default="default-dev-secret-key-must-be-replaced-with-64-random-bytes-in-prod-environment"
    )
    JWT_ACCESS_TTL_MINUTES: int = Field(default=15)
    REFRESH_TTL_DAYS: int = Field(default=7)
    ENCRYPTION_KEY: str = Field(default="MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=")
    COOKIE_SECURE: bool = Field(default=False)
    ADMIN_EMAIL: str = Field(default="admin@repogpt.local")
    ADMIN_PASSWORD: str = Field(default="AdminPassword123!")

    # ---------- Email (only for "Forgot password"; off while SMTP_HOST is empty) ----------
    SMTP_HOST: str | None = Field(default=None)
    SMTP_PORT: int = Field(default=587)
    SMTP_SECURITY: Literal["starttls", "ssl", "none"] = Field(default="starttls")
    SMTP_USER: str | None = Field(default=None)
    SMTP_PASSWORD: str | None = Field(default=None)
    SMTP_FROM: str = Field(default="RepoGPT <noreply@localhost>")

    # ---------- MongoDB ----------
    MONGO_ROOT_USER: str = Field(default="root")
    MONGO_ROOT_PASSWORD: str = Field(default="rootpassword")
    MONGO_APP_USER: str = Field(default="repogpt")
    MONGO_APP_PASSWORD: str = Field(default="apppassword")
    MONGO_HOST: str = Field(default="localhost")
    MONGO_PORT: int = Field(default=27017)
    MONGODB_DB: str = Field(default="repogpt")
    MONGODB_URI: str | None = Field(default=None)

    # ---------- Redis ----------
    REDIS_HOST: str = Field(default="localhost")
    REDIS_PORT: int = Field(default=6379)
    REDIS_PASSWORD: str = Field(default="")
    REDIS_URL: str | None = Field(default=None)

    # ---------- Vector store ----------
    VECTOR_STORE: str = Field(default="chroma")
    CHROMA_HOST: str = Field(default="localhost")
    CHROMA_PORT: int = Field(default=8000)

    # ---------- Storage ----------
    DATA_DIR: str = Field(default="./data")
    MODEL_CACHE_DIR: str = Field(default="./models")

    # ---------- Ingestion limits ----------
    MAX_REPO_SIZE_MB: int = Field(default=300)
    MAX_DOWNLOAD_SIZE_MB: int = Field(default=300)
    MAX_UPLOAD_SIZE_MB: int = Field(default=100)
    MAX_UNCOMPRESSED_SIZE_MB: int = Field(default=600)
    MAX_ARCHIVE_ENTRIES: int = Field(default=30000)
    MAX_FILES: int = Field(default=8000)
    MAX_FILE_SIZE_KB: int = Field(default=1024)
    MAX_CHUNKS_PER_REPO: int = Field(default=60000)

    # ---------- GitHub ----------
    GITHUB_API_URL: str = Field(default="https://api.github.com")
    GITHUB_TOKEN: str | None = Field(default=None)
    GITHUB_WEBHOOK_SECRET: str = Field(default="webhooksecret")

    # ---------- LLM ----------
    LLM_PROVIDER: str = Field(default="gemini")
    LLM_API_KEY: str | None = Field(default=None)
    LLM_BASE_URL: str | None = Field(default=None)
    LLM_MODEL: str | None = Field(default=None)
    LLM_FAST_MODEL: str | None = Field(default=None)
    LLM_TEMPERATURE: float = Field(default=0.1)
    LLM_MAX_OUTPUT_TOKENS: int = Field(default=1500)
    LLM_TIMEOUT_SECONDS: int = Field(default=90)
    LLM_MAX_RPM: int = Field(default=10)
    LLM_MAX_CONCURRENCY: int = Field(default=4)
    LLM_PRICING_JSON: str | None = Field(default=None)

    # ---------- Embeddings & reranking ----------
    EMBEDDING_PROVIDER: str = Field(default="fastembed")
    EMBEDDING_MODEL: str = Field(default="BAAI/bge-small-en-v1.5")
    EMBEDDING_API_KEY: str | None = Field(default=None)
    EMBEDDING_BATCH_SIZE: int = Field(default=32)
    # Fine-tuned ONNX models (training/README.md). When set, EMBEDDING_MODEL / RERANKER_MODEL
    # name the fine-tuned model and these folders hold model.onnx and its tokenizer files.
    EMBEDDING_MODEL_PATH: str | None = Field(default=None)
    RERANKER_MODEL_PATH: str | None = Field(default=None)
    # Search weights, thresholds and confidence calibration learned by app.services.eval.tune.
    TUNED_PARAMS_PATH: str | None = Field(default=None)
    RERANKER_PROVIDER: Literal["fastembed", "none", "fake"] = Field(default="fastembed")
    RERANKER_MODEL: str = Field(default="Xenova/ms-marco-MiniLM-L-6-v2")

    # ---------- Retrieval ----------
    RETRIEVAL_CANDIDATES: int = Field(default=50)
    RERANK_TOP_N: int = Field(default=30)
    CONTEXT_TOP_K: int = Field(default=8)
    CONTEXT_MAX_TOKENS: int = Field(default=6000)
    RRF_K: int = Field(default=60)
    MIN_EVIDENCE_SCORE: float = Field(default=0.30)
    MAX_RETRIEVAL_ATTEMPTS: int = Field(default=2)
    ENABLE_GROUNDING_CHECK: bool = Field(default=True)
    ANSWER_CACHE_TTL_SECONDS: int = Field(default=86400)
    BM25_LRU_CACHE_SIZE: int = Field(default=10)

    # ---------- Quotas & rate limits ----------
    DEFAULT_QUOTA_QUESTIONS_PER_DAY: int = Field(default=200)
    DEFAULT_QUOTA_INGESTIONS_PER_DAY: int = Field(default=10)
    DEFAULT_QUOTA_SYNCS_PER_DAY: int = Field(default=50)
    DEFAULT_QUOTA_REVIEWS_PER_DAY: int = Field(default=20)
    DEFAULT_QUOTA_TOKENS_PER_DAY: int = Field(default=1000000)
    RATE_LIMIT_PER_MINUTE: int = Field(default=120)
    RATE_LIMIT_AUTH_PER_MINUTE: int = Field(default=10)
    RATE_LIMIT_CHAT_PER_MINUTE: int = Field(default=20)

    # ---------- Processes ----------
    API_WORKERS: int = Field(default=1)
    CELERY_CONCURRENCY: int = Field(default=2)
    # Run background jobs (ingest, sync, eval, review) inside the API process instead of
    # Celery. For tests and single-process development only; production uses the workers.
    JOBS_INLINE: bool = Field(default=False)

    # ---------- Phase 2 ----------
    ENABLE_STATIC_ANALYSIS: bool = Field(default=True)
    REVIEW_MAX_FILES: int = Field(default=50)
    REVIEW_MAX_DIFF_LINES: int = Field(default=3000)
    REVIEW_MIN_CONFIDENCE: float = Field(default=0.5)

    # ---------- Production ----------
    DOMAIN: str | None = Field(default=None)
    ACME_EMAIL: str | None = Field(default=None)
    IMAGE_TAG: str | None = Field(default=None)

    @model_validator(mode="after")
    def apply_tuned_params(self) -> "Settings":
        """Use search settings learned by app.services.eval.tune when TUNED_PARAMS_PATH is set."""
        if self.TUNED_PARAMS_PATH and Path(self.TUNED_PARAMS_PATH).is_file():
            tuned = json.loads(Path(self.TUNED_PARAMS_PATH).read_text(encoding="utf-8"))
            if isinstance(tuned.get("rrf_k"), int):
                self.RRF_K = tuned["rrf_k"]
            if isinstance(tuned.get("rerank_top_n"), int):
                self.RERANK_TOP_N = tuned["rerank_top_n"]
        return self

    @model_validator(mode="after")
    def check_llm_provider(self) -> "Settings":
        """Stop on a mistyped provider: requests would otherwise go to OpenAI's address."""
        self.LLM_PROVIDER = self.LLM_PROVIDER.strip().lower()
        if self.LLM_PROVIDER not in LLM_PROVIDERS:
            raise ValueError(f"LLM_PROVIDER must be one of: {', '.join(LLM_PROVIDERS)}")
        if self.LLM_PROVIDER == "openai_compatible" and not (self.LLM_BASE_URL and self.LLM_MODEL):
            raise ValueError("LLM_PROVIDER=openai_compatible needs LLM_BASE_URL and LLM_MODEL")
        return self

    @model_validator(mode="after")
    def reject_insecure_defaults(self) -> "Settings":
        """Refuse to run in production with the public placeholder secrets."""
        weak = [name for name, value in INSECURE_DEFAULTS.items() if getattr(self, name) == value]
        if self.MONGODB_URI:  # its own login is used, not these two
            weak = [name for name in weak if not name.startswith("MONGO_")]
        if not weak:
            return self
        if self.ENVIRONMENT == "production":
            raise ValueError(
                "Insecure default values in production for: "
                + ", ".join(weak)
                + ". Run `make setup` (scripts/generate_secrets.py) or set them explicitly."
            )
        if self.ENVIRONMENT == "development":
            warnings.warn(
                "Using public placeholder secrets for " + ", ".join(weak) + "; never deploy this.",
                stacklevel=2,
            )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    def get_mongodb_uri(self) -> str:
        if (
            self.MONGODB_URI
            and self.MONGODB_URI.strip()
            and not self.MONGODB_URI.strip().startswith("#")
        ):
            return self.MONGODB_URI.strip()
        if self.MONGO_APP_USER and self.MONGO_APP_PASSWORD:
            return (
                f"mongodb://{self.MONGO_APP_USER}:{self.MONGO_APP_PASSWORD}"
                f"@{self.MONGO_HOST}:{self.MONGO_PORT}/{self.MONGODB_DB}?authSource={self.MONGODB_DB}"
            )
        return f"mongodb://{self.MONGO_HOST}:{self.MONGO_PORT}/{self.MONGODB_DB}"

    def get_redis_url(self, db: int = 0) -> str:
        if self.REDIS_URL and self.REDIS_URL.strip() and not self.REDIS_URL.strip().startswith("#"):
            # Explicit URL: replace only the path (database index), keep host, port and auth.
            parts = urlsplit(self.REDIS_URL.strip())
            return urlunsplit((parts.scheme, parts.netloc, f"/{db}", parts.query, parts.fragment))
        auth = f":{self.REDIS_PASSWORD}@" if self.REDIS_PASSWORD else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{db}"


@lru_cache
def get_settings() -> Settings:
    """Singleton getter for application settings."""
    return Settings()
