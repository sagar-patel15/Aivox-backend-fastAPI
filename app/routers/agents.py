"""
Agent Management Routes
Handles CRUD operations for AI agents
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from app.models.agent import (
    AgentCreate, AgentUpdate,
    AgentListResponse, AgentSingleResponse,
    AgentCreateResponse, AgentUpdateResponse, AgentDeleteResponse
)
from app.services.agent_service import AgentService
from app.dependencies import get_agent_service
from app.core.security import get_current_user, get_optional_user
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/agents", tags=["Agents"])


@router.get("", response_model=AgentListResponse)
async def get_agents(
    active_only: bool = Query(True, description="Filter by active status"),
    limit: int = Query(10, ge=1, le=100, description="Number of results"),
    offset: int = Query(0, ge=0, description="Results to skip"),
    search: Optional[str] = Query(None, description="Search by agent name"),
    current_user: Dict = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service)
):
    """
    Get all agents for the current user with pagination and search
    
    Query params:
        - active_only: Filter by active status (default true)
        - limit: Number of results (default 10, max 100)
        - offset: Results to skip (default 0)
        - search: Search by agent name (optional)
        
    Returns:
        List of agents with pagination info
    """
    try:
        user_id = current_user['user_id']
        is_admin = current_user.get('role') == 'admin'
        
        # If admin, get all agents; otherwise get only user's agents
        if is_admin:
            result = agent_service.get_all_agents(
                active_only=active_only,
                limit=limit,
                offset=offset,
                search_name=search
            )
        else:
            result = agent_service.get_all_agents(
                active_only=active_only,
                user_id=user_id,
                limit=limit,
                offset=offset,
                search_name=search
            )
        
        return {
            'success': True,
            'results': result['agents'],
            'count': result['total']
        }
        
    except Exception as e:
        logger.error(f"❌ Error fetching agents: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{agent_id}", response_model=AgentSingleResponse)
async def get_agent(
    agent_id: str,
    agent_service: AgentService = Depends(get_agent_service),
    current_user: Optional[Dict] = Depends(get_optional_user)
):
    """
    Get agent by ID
    
    Returns:
        Agent details
    """
    try:
        agent = agent_service.get_agent_by_id(agent_id)
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='Agent not found'
            )
        
        return {
            'success': True,
            'agent': agent
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error fetching agent: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("", response_model=AgentCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_agent(
    request: AgentCreate,
    current_user: Dict = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service)
):
    """
    Create a new agent for the current user
    
    Args:
        request: Agent creation request
        
    Returns:
        Created agent
    """
    try:
        agent = agent_service.create_agent(
            name=request.name,
            prompt=request.prompt,
            is_active=request.is_active,
            user_id=current_user['user_id']
        )
        
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Agent with name '{request.name}' already exists for this user"
            )
        
        # Convert ObjectId to string
        if agent and '_id' in agent:
            agent['_id'] = str(agent['_id'])
        if agent and 'user_id' in agent:
            agent['user_id'] = str(agent['user_id'])
        
        return {
            'success': True,
            'message': 'Agent created successfully',
            'agent': agent
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error creating agent: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/{agent_id}", response_model=AgentUpdateResponse)
async def update_agent(
    agent_id: str,
    request: AgentUpdate,
    current_user: Dict = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service)
):
    """
    Update an agent
    Users can only update their own agents; admins can update any agent
    
    Args:
        agent_id: Agent ID
        request: Agent update request
        
    Returns:
        Updated agent
    """
    try:
        is_admin = current_user.get('role') == 'admin'
        
        # Build update data
        update_data = {'prompt': request.prompt}
        
        agent = agent_service.update_agent(
            agent_id,
            user_id=current_user['user_id'],
            is_admin=is_admin,
            **update_data
        )
        
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='Agent not found or permission denied'
            )
        
        return {
            'success': True,
            'message': 'Agent updated successfully',
            'agent': agent
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error updating agent: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.delete("/{agent_id}", response_model=AgentDeleteResponse)
async def delete_agent(
    agent_id: str,
    current_user: Dict = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service)
):
    """
    Delete an agent (soft delete)
    Users can only delete their own agents; admins can delete any agent
    
    Args:
        agent_id: Agent ID
        
    Returns:
        Success status
    """
    try:
        is_admin = current_user.get('role') == 'admin'
        
        success = agent_service.delete_agent(
            agent_id,
            user_id=current_user['user_id'],
            is_admin=is_admin
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='Agent not found or permission denied'
            )
        
        return {
            'success': True,
            'message': 'Agent deleted successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error deleting agent: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
