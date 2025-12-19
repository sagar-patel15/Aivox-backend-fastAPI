"""
FastAPI Dependencies
Service injection and database dependencies
"""

from functools import lru_cache
from app.core.database import get_database
from app.services.auth_service import AuthService
from app.services.agent_service import AgentService
from app.services.chatbot_service import ChatbotService


@lru_cache()
def get_auth_service() -> AuthService:
    """Get auth service instance (singleton)"""
    return AuthService()


@lru_cache()
def get_agent_service() -> AgentService:
    """Get agent service instance (singleton)"""
    return AgentService()


@lru_cache()
def get_chatbot_service() -> ChatbotService:
    """Get chatbot service instance (singleton)"""
    return ChatbotService()


def get_db():
    """Get database instance"""
    return get_database()
