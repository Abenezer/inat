from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="INAT_", env_file=".env", extra="ignore")

    env: str = "dev"
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "inat"
    redis_url: str = "redis://localhost:6379"
    taskiq_broker: str = "redis"
    service_api_key: str = "dev-service-key"
    auth_api_url: str = "https://iam.truwrk.lo"
    catch_api_url: str = "http://localhost:3001"
    catch_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_model: str = "google/gemini-2.5-flash"
    s3_endpoint: str = "localhost:9000"
    s3_access_key: str = "rustfsadmin"
    s3_secret_key: str = "rustfsadmin"
    s3_secure: bool = False
    default_storage_bucket: str = "documents"
    max_file_size_bytes: int = 25 * 1024 * 1024
    review_base_url: str = "http://localhost:8000"
    dispatch_max_attempts: int = 5
    dispatch_retry_base_seconds: float = 60.0