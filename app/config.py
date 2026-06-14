from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DB_HOST: str 
    DB_PORT: int = 3306
    DB_USER: str 
    DB_PASSWORD: str 
    DB_NAME: str = "CAPC_ENCOUNTER_ACCURACY_REPORT"

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen3:32b"

    MAX_ROWS: int = 500
    MAX_RETRIES: int = 3

    class Config:
        env_file = ".env"


settings = Settings()
