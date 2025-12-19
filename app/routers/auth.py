"""
Authentication Routes
Handles user registration, login, and profile endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, status
from app.models.auth import (
    SignupRequest, SignupResponse, 
    LoginRequest, LoginResponse,
    LogoutResponse, MeResponse
)
from app.services.auth_service import AuthService
from app.dependencies import get_auth_service
from app.core.security import get_current_user
from typing import Dict
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/signup", response_model=SignupResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    request: SignupRequest,
    auth_service: AuthService = Depends(get_auth_service)
):
    """
    Register a new user
    
    Args:
        request: Signup request with name, email, password, role
        
    Returns:
        JWT token and user data
    """
    try:
        result = auth_service.signup(
            name=request.name,
            email=request.email,
            password=request.password,
            role=request.role
        )
        
        if result['success']:
            return result
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get('error', 'Signup failed')
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Signup error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("/login", response_model=LoginResponse)
async def login(
    request: LoginRequest,
    auth_service: AuthService = Depends(get_auth_service)
):
    """
    Login user and return JWT token
    
    Args:
        request: Login request with email and password
        
    Returns:
        JWT token and user data
    """
    try:
        result = auth_service.login(
            email=request.email,
            password=request.password
        )
        
        if result['success']:
            return result
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=result.get('error', 'Login failed')
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Login error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/me", response_model=MeResponse)
async def get_current_user_info(
    current_user: Dict = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service)
):
    """
    Get current authenticated user info
    
    Requires: JWT token in Authorization header
    
    Returns:
        User data
    """
    try:
        user_data = auth_service.get_user_by_id(current_user['user_id'])
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='User not found'
            )
        
        return {
            'success': True,
            'user': user_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Get user error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("/logout", response_model=LogoutResponse)
async def logout(current_user: Dict = Depends(get_current_user)):
    """
    Logout user (client-side token deletion)
    
    Requires: JWT token in Authorization header
    
    Returns:
        Success message
    """
    try:
        logger.info(f"✅ User logged out: {current_user['email']}")
        
        return {
            'success': True,
            'message': 'Logged out successfully'
        }
        
    except Exception as e:
        logger.error(f"❌ Logout error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
