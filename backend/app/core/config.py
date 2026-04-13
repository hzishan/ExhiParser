from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env 永遠從 backend/ 目錄找，不管從哪裡啟動 uvicorn
_ENV_FILE = Path(__file__).parent.parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # NocoDB
    nocodb_base_url: str = "http://localhost:8080"
    nocodb_api_token: str = ""
    nocodb_vendor_table_id: str = ""
    nocodb_project_table_id: str = ""

    # LLM Provider: claude | gemini | ollama | vllm
    llm_provider: str = "claude"

    # Anthropic (Claude)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-4-6"

    # Google Gemini（接受 GEMINI_API_KEY 或 GOOGLE_API_KEY）
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # Ollama (本地)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2-vision"   # 有 vision 能力的 model 才能解析圖片

    # vLLM (OpenAI-compatible)
    vllm_base_url: str = "http://localhost:8001/v1"
    vllm_model: str = "mistralai/Mistral-7B-Instruct-v0.3"
    vllm_api_key: str = "EMPTY"             # vLLM 預設不需要 key，填 EMPTY

    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]


settings = Settings()

