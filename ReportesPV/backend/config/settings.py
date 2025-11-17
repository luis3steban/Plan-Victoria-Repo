"""
Configuration module for MCP Chat Backend
"""
import os
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings"""
    
    # API Configuration
    api_title: str = "MCP Chat API (CLI-Compatible)"
    api_description: str = "API that uses exact same logic as CLI agent for consistent responses"
    api_version: str = "2.0.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    
    # CORS Configuration
    cors_origins: list = ["http://localhost:3000", "http://127.0.0.1:3000", "*"]
    cors_allow_credentials: bool = True
    cors_allow_methods: list = ["*"]
    cors_allow_headers: list = ["*"]
    
    # MCP Configuration
    mcp_url: str = Field(default="http://host.docker.internal:8080/tools", env="MCP_MONGODB_URL")
    
    # MongoDB Configuration
    mongo_uri: str = Field(default="mongodb://host.docker.internal:27017", env="MONGO_URI")
    db_name: str = Field(default="ssa", env="DB_NAME")
    allowed_collections: list = ["answers", "customers"]
    
    # Neo4j Configuration
    neo4j_uri: str = Field(default="bolt://localhost:7687", env="NEO4J_URI")
    neo4j_user: str = Field(default="neo4j", env="NEO4J_USER")
    neo4j_password: str = Field(default="password", env="NEO4J_PASSWORD")
    
    # OpenAI Configuration
    openai_api_key: Optional[str] = Field(default=None, env="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", env="OPENAI_MODEL")
    
    # Email Configuration
    smtp_server: str = Field(default="smtp.gmail.com", env="SMTP_SERVER")
    smtp_port: int = Field(default=587, env="SMTP_PORT")
    smtp_user: Optional[str] = Field(default=None, env="SMTP_USER")
    smtp_password: Optional[str] = Field(default=None, env="SMTP_PASSWORD")
    recipient_email: Optional[str] = Field(default=None, env="RECIPIENT_EMAIL")
    
    # Google Drive Configuration
    service_account_file: Optional[str] = Field(default=None, env="SERVICE_ACCOUNT_FILE")
    drive_folder_id: Optional[str] = Field(default=None, env="DRIVE_FOLDER_ID")
    
    # File Storage Configuration
    reports_dir: str = Field(default="reports", env="REPORTS_DIR")
    memory_path: str = Field(default="memory.json", env="MCP_CHAT_MEMORY")
    
    # Logging Configuration
    verbose: bool = Field(default=False, env="MCP_VERBOSE")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    
    # PDF Configuration
    pdf_dir: str = Field(default="reports", env="PDF_DIR")
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        # Allow extra environment variables so loading .env with names that don't
        # exactly match field names won't raise a ValidationError when running
        # lightweight test scripts (e.g. test_neo4j_service.py).
        extra = "ignore"


# Global settings instance
settings = Settings()