from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str = ""
    base_llm_model: str = "gpt-6-luna"
    finetuned_parser_model: str = "gpt-6-luna"
    finetuned_generator_model: str = "gpt-6-luna"
    vision_model: str = "gpt-6-luna"
    llm_reasoning_effort: str | None = "none"
    embedding_model: str = "text-embedding-3-small"
    recycle_team_data_dir: str | None = None
    api_base_url: str | None = None
    kakao_rest_api_key: str = ""
    kakao_client_secret: str = ""
    kakao_redirect_uri: str | None = None
    auth_jwt_secret: str = ""
    auth_token_expire_minutes: int = 60 * 24 * 7
    admin_api_key: str = ""
    public_data_api_key: str = ""
    collection_points_dir: str = "./data/raw/collection_points"

    chroma_persist_dir: str = "./data/chroma_db_v2"
    chroma_collection_name: str = "waste_rules_v2"
    database_url: str = "sqlite:///./data/recycle_all.db"

    mcp_server_script: str = "./mcp_server/server.py"
    mcp_server_transport: str = "stdio"
    mcp_use_inprocess: bool = True

    top_k_docs: int = 5
    min_relevance_score: float = 0.20
    max_retrieve_retries: int = 1
    strict_grounding: bool = True

    app_env: str = "development"
    log_level: str = "INFO"
    cors_allow_origins: list[str] = ["*"]

    use_local_lora: bool = False
    local_lora_adapter_path: str = "models/disposal-qwen-lora-adapter"
    local_base_model: str = "Qwen/Qwen2.5-3B-Instruct"


settings = Settings()