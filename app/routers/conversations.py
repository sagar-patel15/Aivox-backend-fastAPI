"""
Conversation Routes
Handles conversation creation and retrieval
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from app.models.conversation import (
    ConversationCreate, ConversationCreateResponse,
    ConversationListResponse
)
from app.services.agent_service import AgentService
from app.dependencies import get_agent_service, get_db
from app.core.security import get_current_user, get_optional_user
from typing import Dict, Optional
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


@router.post("", response_model=ConversationCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    request: ConversationCreate,
    agent_service: AgentService = Depends(get_agent_service),
    current_user: Optional[Dict] = Depends(get_optional_user)
):
    """
    Create a new conversation for an agent
    
    Args:
        request: Conversation creation request
        
    Returns:
        Conversation details
    """
    try:
        logger.info(f"\n{'='*60}")
        logger.info("🆕 CREATE CONVERSATION")
        logger.info(f"{'='*60}")
        logger.info(f"📨 Session ID: {request.session_id}")
        logger.info(f"🤖 Agent ID: {request.agent_id}")
        logger.info(f"👤 User ID: {request.user_id}")
        
        conversation = agent_service.create_conversation(
            session_id=request.session_id,
            agent_id=request.agent_id,
            user_id=request.user_id
        )
        
        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Failed to create conversation'
            )
        
        # Add start_timestamp if provided
        if request.start_timestamp:
            db = get_db()
            db['conversations'].update_one(
                {'_id': ObjectId(conversation['_id'])},
                {'$set': {'start_timestamp': request.start_timestamp}}
            )
            conversation['start_timestamp'] = request.start_timestamp
        
        conversation['_id'] = str(conversation['_id'])
        conversation['agent_id'] = str(conversation['agent_id'])
        
        logger.info(f"✅ Conversation created: {conversation['_id']}")
        logger.info(f"{'='*60}\n")
        
        return {
            'success': True,
            'message': 'Conversation created successfully',
            'conversation': conversation
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error creating conversation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("", response_model=ConversationListResponse)
async def get_conversations(
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: Dict = Depends(get_current_user)
):
    """
    Get all conversations for the authenticated user with pagination
    
    Query params:
        - limit: Number of results (default 10, max 100)
        - offset: Results to skip (default 0)
        
    Returns:
        List of conversations (metadata only) with pagination info
    """
    try:
        logger.info(f"\n{'='*60}")
        logger.info("📖 GET USER CONVERSATIONS")
        logger.info(f"{'='*60}")
        
        user_id = current_user['user_id']
        logger.info(f"👤 User ID from token: {user_id}")
        logger.info(f"📊 Limit: {limit}, Offset: {offset}")
        
        db = get_db()
        
        # Get total count
        total_count = db['conversations'].count_documents({'user_id': user_id})
        
        # Get conversations with pagination
        conversations = list(
            db['conversations']
            .find({'user_id': user_id})
            .sort('created_at', -1)
            .skip(offset)
            .limit(limit)
        )
        
        logger.info(f"📊 Found {len(conversations)} conversations (total: {total_count})")
        
        # Prepare conversation objects
        result_conversations = []
        for conv in conversations:
            conversation_obj = {
                '_id': str(conv['_id']),
                'session_id': conv.get('session_id'),
                'agent_id': conv.get('agent_id'),
                'user_id': conv.get('user_id'),
                'start_timestamp': conv.get('start_timestamp'),
                'end_timestamp': conv.get('end_timestamp'),
                'created_at': conv.get('created_at'),
                'updated_at': conv.get('updated_at')
            }
            result_conversations.append(conversation_obj)
        
        logger.info(f"✅ Returning {len(result_conversations)} conversations")
        logger.info(f"{'='*60}\n")
        
        return {
            'success': True,
            'results': result_conversations,
            'count': total_count
        }
        
    except Exception as e:
        logger.error(f"❌ Error fetching conversations: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/sessions/{session_id}/conversations")
async def get_session_conversations(
    session_id: str,
    agent_service: AgentService = Depends(get_agent_service),
    current_user: Optional[Dict] = Depends(get_optional_user)
):
    """
    Get all conversations for a session
    
    Args:
        session_id: Session ID
        
    Returns:
        List of conversations for the session
    """
    try:
        conversations = agent_service.get_session_conversations(session_id)
        
        # Convert ObjectId to string
        for conv in conversations:
            conv['_id'] = str(conv['_id'])
            if 'agent_id' in conv:
                conv['agent_id'] = str(conv['agent_id'])
        
        return {
            'success': True,
            'session_id': session_id,
            'conversations': conversations,
            'count': len(conversations)
        }
        
    except Exception as e:
        logger.error(f"❌ Error fetching session conversations: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
