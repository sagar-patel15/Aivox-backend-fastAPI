"""
Common response models
"""

from pydantic import BaseModel
from typing import Any, Optional


class SuccessResponse(BaseModel):
    """Generic success response"""
    success: bool
    message: Optional[str] = None


class ErrorResponse(BaseModel):
    """Generic error response"""
    success: bool = False
    error: str


class HealthResponse(BaseModel):
    """Health check response"""
    status: str
    message: str
