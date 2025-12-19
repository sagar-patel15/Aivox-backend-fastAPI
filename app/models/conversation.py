"""
Conversation and Message Pydantic Models
Request and response models for conversations and messages
"""

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class MessageCreate(BaseModel):
    """Single message creation"""
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str
    timestamp: Optional[str] = None


class MessageBatchCreate(BaseModel):
    """Batch message creation"""
    messages: List[MessageCreate]
    end_timestamp: Optional[str] = None


class MessageResponse(BaseModel):
    """Message response"""
    role: str
    content: str
    timestamp: Optional[str] = None


class ConversationCreate(BaseModel):
    """Conversation creation request"""
    session_id: str
    agent_id: str
    user_id: Optional[str] = None
    start_timestamp: Optional[str] = None


class ConversationResponse(BaseModel):
    """Conversation response"""
    id: str = Field(alias="_id")
    session_id: str
    agent_id: str
    user_id: Optional[str] = None
    start_timestamp: Optional[str] = None
    end_timestamp: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    class Config:
        populate_by_name = True


class ConversationCreateResponse(BaseModel):
    """Conversation creation response"""
    success: bool
    message: str
    conversation: ConversationResponse


class ConversationListResponse(BaseModel):
    """Conversations list response"""
    success: bool
    results: List[ConversationResponse]
    count: int


class MessageSaveResponse(BaseModel):
    """Message save response"""
    success: bool
    message: str
    conversation_id: str
    count: Optional[int] = None
    messages: Optional[List[MessageResponse]] = None
    transcript: Optional[str] = None


class MessageListResponse(BaseModel):
    """Messages list response"""
    success: bool
    conversation_id: str
    results: List[MessageResponse]
    count: int


class SaveConversationRequest(BaseModel):
    """Save conversation to n8n request"""
    agent_id: str
    session_id: str
    user_id: Optional[str] = None
    timestamp: Optional[str] = None
    messages: List[MessageCreate]
