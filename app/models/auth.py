"""
Authentication Pydantic Models
Request and response models for authentication endpoints
"""

from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime


class SignupRequest(BaseModel):
    """User signup request"""
    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    role: Optional[str] = Field(default="user", pattern="^(user|admin)$")


class LoginRequest(BaseModel):
    """User login request"""
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """JWT token response"""
    token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """User data response"""
    id: str = Field(alias="_id")
    name: str
    email: str
    role: str
    created_at: Optional[datetime] = None
    
    class Config:
        populate_by_name = True


class SignupResponse(BaseModel):
    """Signup response"""
    success: bool
    message: str
    token: str
    user: UserResponse


class LoginResponse(BaseModel):
    """Login response"""
    success: bool
    message: str
    token: str
    user: UserResponse


class LogoutResponse(BaseModel):
    """Logout response"""
    success: bool
    message: str


class MeResponse(BaseModel):
    """Current user response"""
    success: bool
    user: UserResponse
