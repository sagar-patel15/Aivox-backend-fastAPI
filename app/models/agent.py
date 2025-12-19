"""
Agent Pydantic Models
Request and response models for agent management endpoints
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime


class AgentCreate(BaseModel):
    """Agent creation request"""
    name: str = Field(..., min_length=1, max_length=100)
    prompt: str = Field(..., min_length=1)
    is_active: Optional[bool] = True


class AgentUpdate(BaseModel):
    """Agent update request"""
    prompt: str = Field(..., min_length=1)
    # visit_n8n: Optional[bool] = None
    # n8n_keywords: Optional[list] = None


class AgentResponse(BaseModel):
    """Agent response"""
    id: str = Field(alias="_id")
    name: str
    prompt: str
    is_active: bool
    user_id: Optional[str] = None
    visit_n8n: Optional[bool] = False
    n8n_keywords: Optional[list] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    class Config:
        populate_by_name = True


class AgentListResponse(BaseModel):
    """Agent list response with pagination"""
    success: bool
    results: list[AgentResponse]
    count: int


class AgentSingleResponse(BaseModel):
    """Single agent response"""
    success: bool
    agent: AgentResponse


class AgentCreateResponse(BaseModel):
    """Agent creation response"""
    success: bool
    message: str
    agent: AgentResponse


class AgentUpdateResponse(BaseModel):
    """Agent update response"""
    success: bool
    message: str
    agent: AgentResponse


class AgentDeleteResponse(BaseModel):
    """Agent deletion response"""
    success: bool
    message: str
