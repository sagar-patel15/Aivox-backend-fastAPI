"""
FastAPI Configuration Management
Centralized configuration using Pydantic settings
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
import os


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # App Settings
    APP_NAME: str = "AWS Realtime Voicebot API"
    DEBUG: bool = False
    
    # Server Settings
    HOST: str = "0.0.0.0"
    PORT: int = 5000
    
    # MongoDB
    MONGODB_URI: str
    MONGODB_DB: str = "chatbot_db"
    
    # AWS Credentials
    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    AWS_DEFAULT_REGION: str = "us-east-1"
    AWS_REGION: Optional[str] = "us-east-1"  # Alternative name
    
    # S3 Configuration (Optional)
    S3_BUCKET_NAME: Optional[str] = None
    S3_REGION: Optional[str] = None
    
    # Lambda Configuration (Optional)
    USE_LAMBDA: bool = False
    LAMBDA_FUNCTION_NAME: Optional[str] = None
    
    # JWT Settings - Support both JWT_SECRET_KEY and JWT_SECRET
    JWT_SECRET_KEY: Optional[str] = None
    JWT_SECRET: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    JWT_EXPIRY_HOURS: Optional[int] = 24  # Alternative name
    
    # OpenAI
    OPENAI_API_KEY: str
    OPENAI_MODEL: str = "gpt-3.5-turbo"
    OPENAI_MAX_TOKENS: Optional[int] = 150
    OPENAI_TEMPERATURE: Optional[float] = 0.7
    
    # n8n Integration
    N8N_ENABLED: bool = False
    N8N_WEBHOOK_URL: Optional[str] = None
    N8N_TIMEOUT: int = 5
    N8N_PREPROCESSING_ENABLED: bool = False
    N8N_PREPROCESSING_URL: Optional[str] = None
    N8N_PREPROCESSING_TIMEOUT: int = 10
    
    # File Upload Settings
    UPLOAD_FOLDER: str = "uploads"
    MAX_FILE_SIZE: int = 100 * 1024 * 1024  # 100MB
    ALLOWED_EXTENSIONS: set = {"wav", "mp3", "m4a", "flac", "ogg", "webm"}
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "allow"  # Allow extra fields from .env
    
    def get_jwt_secret(self) -> str:
        """Get JWT secret from either JWT_SECRET_KEY or JWT_SECRET"""
        return self.JWT_SECRET_KEY or self.JWT_SECRET or "change-this-secret-key"


# Global settings instance
settings = Settings()
