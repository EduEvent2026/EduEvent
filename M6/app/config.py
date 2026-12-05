from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "EduEvent - Attendance Service (Module 6)"

    database_url: str = (
        "mysql+pymysql://eduevent:eduevent@localhost:3307/eduevent_attendance"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    auth_api_url: str = "http://auth:8001"
    events_api_url: str = "http://events:8002"
    registrations_api_url: str = "http://registrations:8004"
    keycloak_jwks_url: str = (
    "http://keycloak:8080/realms/eduevent/protocol/openid-connect/certs"
    )
    http_timeout_seconds: float = 5.0
    dev_mock_external_apis: bool = False
    dev_auth_bypass: bool = True


settings = Settings()