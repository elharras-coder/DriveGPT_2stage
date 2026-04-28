from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # API Settings
    PROJECT_NAME: str = "DriveWheel AI"
    API_V1_STR: str = "/api/v1"
    
    # Database
    DATABASE_URL: str = "sqlite:///./data/wheel_fitting.db"
    
    # Kie.ai API
    KIE_AI_API_KEY: str = "f1459a5c551f33f8ff53f476b86cfcd3"
    KIE_AI_BASE_URL: str = "https://api.kie.ai"
    KIE_AI_MODEL_ID: str = "nano-banana-2"
    
    # Security
    ALLOWED_ORIGINS: list = ["*"] # Для Lovable

    class Config:
        case_sensitive = True

settings = Settings()
