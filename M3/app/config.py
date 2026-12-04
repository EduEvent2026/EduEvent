from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    module2_base_url: str = "http://127.0.0.1:8000/api/v1"
    module2_timeout: int = 5

    class Config:
        env_file = ".env"


settings = Settings()
