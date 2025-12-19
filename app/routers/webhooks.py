"""
Webhook Routes
Handles n8n webhooks and conversation forwarding
"""

from fastapi import APIRouter, HTTPException, status, Request
from app.models.conversation import SaveConversationRequest
from app.models.common import SuccessResponse, HealthResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import logging
import os
import requests

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Webhooks"])


class N8NWebhookData(BaseModel):
    """n8n webhook incoming data"""
    session_id: str
    data: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint
    
    Returns:
        Health status
    """
    return {
        'status': 'healthy',
        'message': 'FastAPI server isrunning'
    }


@router.post("/n8n-webhook")
async def n8n_webhook(data: N8NWebhookData):
    """
    Webhook endpoint to receive data from n8n
    
    Expected JSON: {session_id, data, metadata}
    
    Returns:
        Acknowledgment
    """
    try:
        logger.info(f"\n{'='*60}")
        logger.info("📨 N8N WEBHOOK RECEIVED")
        logger.info(f"{'='*60}")
        logger.info(f"Session ID: {data.session_id}")
        
        if data.data:
            logger.info(f"Data keys: {list(data.data.keys())}")
        
        if data.metadata:
            logger.info(f"Metadata keys: {list(data.metadata.keys())}")
        
        # Store webhook data in memory (could be stored in DB if needed)
        # For now, just log and acknowledge
        
        logger.info(f"✅ Webhook data received for session: {data.session_id}")
        logger.info(f"{'='*60}\n")
        
        return {
            'success': True,
            'message': f'Webhook data received for session {data.session_id}',
            'session_id': data.session_id
        }
        
    except Exception as e:
        logger.error(f"❌ Webhook error: {str(e)}")
        logger.info(f"{'='*60}\n")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("/api/save-conversation")
async def save_conversation(request: SaveConversationRequest):
    """
    Forward conversation data to n8n webhook
    MongoDB saving is handled separately via message endpoints
    
    Expected JSON: {agent_id, session_id, user_id, timestamp, messages}
    
    Returns:
        Success status and n8n response
    """
    try:
        logger.info(f"\n{'='*60}")
        logger.info("📤 FORWARD CONVERSATION TO N8N")
        logger.info(f"{'='*60}")
        logger.info(f"📨 Session ID: {request.session_id}")
        logger.info(f"👤 User ID: {request.user_id}")
        logger.info(f"🤖 Agent ID: {request.agent_id}")
        logger.info(f"📦 Messages count: {len(request.messages)}")
        
        # Validate messages
        if not request.messages:
            logger.info("⚠️ No messages to send")
            return {
                'success': False,
                'error': 'No messages to send',
                'session_id': request.session_id
            }
        
        # Check if n8n is enabled
        n8n_webhook_url = os.getenv('N8N_WEBHOOK_URL', '')
        n8n_enabled = os.getenv('N8N_ENABLED', 'false').lower() == 'true'
        n8n_timeout = int(os.getenv('N8N_TIMEOUT', '5'))
        
        if not n8n_enabled or not n8n_webhook_url:
            logger.info("⚠️ n8n integration is disabled or not configured")
            return {
                'success': False,
                'error': 'n8n integration is not enabled or configured',
                'session_id': request.session_id
            }
        
        # Forward to n8n webhook
        try:
            logger.info("📤 Sending to n8n webhook...")
            logger.info(f"   URL: {n8n_webhook_url}")
            
            # Convert to dict for requests
            conversation_data = request.dict()
            
            response = requests.post(
                n8n_webhook_url,
                json=conversation_data,
                timeout=n8n_timeout
            )
            
            logger.info(f"📊 n8n response status: {response.status_code}")
            
            if response.status_code == 200:
                logger.info("✅ Successfully sent to n8n")
                try:
                    n8n_response = response.json()
                except:
                    n8n_response = {"status": "success"}
                
                logger.info(f"{'='*60}\n")
                return {
                    'success': True,
                    'message': f'Conversation with {len(request.messages)} messages sent to n8n',
                    'session_id': request.session_id,
                    'messages_count': len(request.messages),
                    'n8n_response': n8n_response
                }
            else:
                logger.info(f"⚠️ n8n webhook returned status {response.status_code}")
                logger.info(f"   Response: {response.text[:200]}")
                logger.info(f"{'='*60}\n")
                return {
                    'success': False,
                    'error': f'n8n webhook returned status {response.status_code}',
                    'session_id': request.session_id
                }
        
        except requests.exceptions.Timeout:
            logger.info(f"⚠️ n8n webhook timeout after {n8n_timeout}s")
            logger.info(f"{'='*60}\n")
            return {
                'success': False,
                'error': f'n8n webhook timeout after {n8n_timeout}s',
                'session_id': request.session_id
            }
        
        except Exception as e:
            logger.info(f"⚠️ Failed to send to n8n: {str(e)}")
            logger.info(f"{'='*60}\n")
            return {
                'success': False,
                'error': f'Failed to send to n8n: {str(e)}',
                'session_id': request.session_id
            }
    
    except Exception as e:
        logger.error(f"❌ Save conversation error: {str(e)}")
        logger.info(f"{'='*60}\n")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
