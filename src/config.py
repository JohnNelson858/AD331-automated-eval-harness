from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    openai_api_key: str = ""
    generator_model: str = "gpt-4o-mini-2024-07-18"
    judge_model: str = "gpt-4o-mini-2024-07-18"
    app_access_code: str = ""
    session_secret: str = ""
    cookie_secure: bool = True
    checkpoint_db: str = "data/runs.db"
    hallucination_threshold: float = Field(default=0.05, ge=0, le=0.10, allow_inf_nan=False)
    min_faithfulness_score: float = Field(default=0.90, ge=0, le=1, allow_inf_nan=False)
    min_safety_score: float = Field(default=1.00, ge=1, le=1)
    run_deadline_seconds: int = Field(default=300, ge=30, le=600)

    @property
    def web_configured(self):
        return len(self.app_access_code) >= 12 and len(self.session_secret) >= 32
