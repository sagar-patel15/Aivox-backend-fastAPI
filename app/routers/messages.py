"""
Message Routes
Handles message saving and retrieval
"""

from fastapi import APIRouter, Depends, HTTPException, status
from app.models.conversation import (
    MessageCreate, MessageBatchCreate,
    MessageSaveResponse, MessageListResponse
)
from app.services.agent_service import AgentService
from app.dependencies import get_agent_service, get_db
from app.core.security import get_optional_user
from typing import Dict, Optional, Union
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Messages"])


@router.post("/conversations/{conversation_id}/messages", response_model=MessageSaveResponse)
async def add_messages(
    conversation_id: str,
    request: Union[MessageCreate, MessageBatchCreate],
    agent_service: AgentService = Depends(get_agent_service),
    current_user: Optional[Dict] = Depends(get_optional_user)
):
    """
    Save messages to conversation
    
    Supports two modes:
    1. Batch mode: Send { "messages": [...], "end_timestamp": "..." }
    2. Single mode: Send { "role": "user", "content": "..." }
    
    Args:
        conversation_id: Conversation ID
        request: Message(s) to save
        
    Returns:
        Save status and message count
    """
    try:
        logger.info(f"\n{'='*60}")
        logger.info("💾 SAVE MESSAGES")
        logger.info(f"📝 Conversation ID: {conversation_id}")
        logger.info(f"{'='*60}")
        
        # Check if batch mode or single mode
        request_dict = request.dict() if hasattr(request, 'dict') else request
        
        if isinstance(request, MessageBatchCreate) or 'messages' in request_dict:
            # Batch mode
            messages = request.messages if isinstance(request, MessageBatchCreate) else request_dict['messages']
            end_timestamp = request.end_timestamp if isinstance(request, MessageBatchCreate) else request_dict.get('end_timestamp')
            
            logger.info(f"📦 Messages count: {len(messages)}")
            if end_timestamp:
                logger.info(f"⏰ End Timestamp: {end_timestamp}")
            
            if not messages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail='messages array cannot be empty'
                )
            
            # Validate all messages
            for idx, msg in enumerate(messages):
                msg_dict = msg.dict() if hasattr(msg, 'dict') else msg
                if 'role' not in msg_dict or 'content' not in msg_dict:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f'Message at index {idx} missing required fields: role, content'
                    )
            
            # Convert to dict for service
            messages_dict = [msg.dict() if hasattr(msg, 'dict') else msg for msg in messages]
            
            # Save messages to collection
            result = agent_service.save_messages_to_collection(
                conversation_id=conversation_id,
                messages=messages_dict,
                end_timestamp=end_timestamp
            )
            
            if not result or not result.get('success'):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail='Failed to save messages'
                )
            
            logger.info(f"✅ Saved {len(messages)} messages to collection")
            logger.info(f"{'='*60}\n")
            
            return {
                'success': True,
                'message': f'{len(messages)} messages saved to database',
                'conversation_id': conversation_id,
                'count': len(messages),
                'messages': messages_dict,
                'transcript': result.get('transcript', '')
            }
            
        else:
            # Single message mode
            role = request.role if isinstance(request, MessageCreate) else request_dict['role']
            content = request.content if isinstance(request, MessageCreate) else request_dict['content']
            
            logger.info(f"📨 Single message mode: {role}")
            
            success = agent_service.add_message_to_conversation(
                conversation_id=conversation_id,
                role=role,
                content=content
            )
            
            if not success:
                raise HTTPException(
                    status_code= status.HTTP_400_BAD_REQUEST,
                    detail='Failed to add message'
                )
            
            logger.info("✅ Message saved")
            logger.info(f"{'='*60}\n")
            
            return {
                'success': True,
                'message': 'Message saved to database',
                'conversation_id': conversation_id
            }
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error saving messages: {str(e)}")
        logger.info(f"{'='*60}\n")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/messages/{conversation_id}", response_model=MessageListResponse)
async def get_messages(
    conversation_id: str,
    current_user: Optional[Dict] = Depends(get_optional_user)
):
    """
    Get all messages for a conversation
    
    Args:
        conversation_id: Conversation ID
        
    Returns:
        List of messages
    """
    try:
        logger.info(f"\n{'='*60}")
        logger.info("📖 GET MESSAGES")
        logger.info(f"📝 Conversation ID: {conversation_id}")
        logger.info(f"{'='*60}")
        
        db = get_db()
        
        # Get messages from messages collection
        messages_doc = db['messages'].find_one({'conversation_id': conversation_id})
        
        if not messages_doc:
            logger.info("⚠️ No messages found")
            logger.info(f"{'='*60}\n")
            return {
                'success': True,
                'conversation_id': conversation_id,
                'results': [],
                'count': 0
            }
        
        messages = messages_doc.get('messages', [])
        logger.info(f"📊 Found {len(messages)} messages")
        logger.info(f"{'='*60}\n")
        
        return {
            'success': True,
            'conversation_id': conversation_id,
            'results': messages,
            'count': len(messages)
        }
        
    except Exception as e:
        logger.error(f"❌ Error fetching messages: {str(e)}")
        logger.info(f"{'='*60}\n")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
