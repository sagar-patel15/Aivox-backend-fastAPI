"""
Conversation History Service
Handles storage and retrieval of conversation history in MongoDB
"""

from app.core.database import get_database
from datetime import datetime
from bson.objectid import ObjectId
from typing import Optional, Dict, List
import logging

logger = logging.getLogger(__name__)


class ConversationHistoryService:
    """Service for managing conversation history persistence in MongoDB"""
    
    def __init__(self):
        self.db = get_database()
        self.conversations_col = self.db['conversations']
    
    def get_or_create_conversation(self, user_id: str, agent_id: Optional[str] = None, session_id: Optional[str] = None) -> Optional[Dict]:
        """
        Get existing conversation by user_id + agentId or create a new one
        
        Args:
            user_id: User identifier
            agent_id: Optional agent identifier
            session_id: Optional session identifier
            
        Returns:
            Conversation document with _id
        """
        try:
            # Build query to find existing conversation
            query = {'user_id': user_id}
            
            if agent_id:
                # Convert to ObjectId if string
                if isinstance(agent_id, str) and len(agent_id) == 24:
                    try:
                        query['agent_id'] = ObjectId(agent_id)
                    except:
                        query['agent_id'] = agent_id
                else:
                    query['agent_id'] = agent_id
            else:
                # If no agent_id, ensure we match conversations without agent_id
                query['agent_id'] = None
            
            # Try to find existing conversation
            conversation = self.conversations_col.find_one(query)
            
            if conversation:
                logger.info(f"✅ Found existing conversation: {conversation['_id']}")
                return conversation
            
            # Create new conversation if not found
            logger.info(f"📝 Creating new conversation for user: {user_id}, agent: {agent_id}")
            
            conversation = {
                'user_id': user_id,
                'agent_id': ObjectId(agent_id) if agent_id and isinstance(agent_id, str) and len(agent_id) == 24 else agent_id,
                'session_id': session_id,
                'messages': [],
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }
            
            result = self.conversations_col.insert_one(conversation)
            conversation['_id'] = result.inserted_id
            
            logger.info(f"✅ Created new conversation: {conversation['_id']}")
            return conversation
            
        except Exception as e:
            logger.error(f"❌ Error in get_or_create_conversation: {str(e)}")
            import traceback
            traceback.print_exc()
            return None
    
    def save_message(self, user_id: str, role: str, content: str, agent_id: Optional[str] = None, session_id: Optional[str] = None) -> bool:
        """
        Save a message to the conversation
        Automatically finds or creates the conversation based on user_id + agentId
        
        Args:
            user_id: User identifier
            role: Message role ('user' or 'assistant')
            content: Message content
            agent_id: Optional agent identifier
            session_id: Optional session identifier
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not content or not content.strip():
                logger.warning("⚠️ Empty message content, skipping save")
                return False
            
            # Get or create conversation
            conversation = self.get_or_create_conversation(user_id, agent_id, session_id)
            
            if not conversation:
                logger.error("❌ Failed to get/create conversation")
                return False
            
            conversation_id = conversation['_id']
            
            # Create message document
            message = {
                'role': role,
                'content': content,
                'timestamp': datetime.utcnow()
            }
            
            # Append message to conversation
            result = self.conversations_col.update_one(
                {'_id': conversation_id},
                {
                    '$push': {'messages': message},
                    '$set': {'updated_at': datetime.utcnow()}
                }
            )
            
            if result.modified_count > 0:
                logger.info(f"✅ Saved {role} message to conversation {conversation_id}")
                return True
            else:
                logger.warning(f"⚠️ No document modified when saving message")
                return False
            
        except Exception as e:
            logger.error(f"❌ Error saving message: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_conversation_history(self, user_id: str, agent_id: Optional[str] = None) -> Optional[Dict]:
        """
        Get conversation history for user_id + agentId
        
        Args:
            user_id: User identifier
            agent_id: Optional agent identifier
            
        Returns:
            Conversation document with messages or None
        """
        try:
            query = {'user_id': user_id}
            
            if agent_id:
                if isinstance(agent_id, str) and len(agent_id) == 24:
                    try:
                        query['agent_id'] = ObjectId(agent_id)
                    except:
                        query['agent_id'] = agent_id
                else:
                    query['agent_id'] = agent_id
            else:
                query['agent_id'] = None
            
            conversation = self.conversations_col.find_one(query)
            
            if conversation:
                # Convert ObjectIds to strings for JSON serialization
                conversation['_id'] = str(conversation['_id'])
                if conversation.get('agent_id'):
                    conversation['agent_id'] = str(conversation['agent_id'])
                logger.info(f"✅ Retrieved conversation history with {len(conversation.get('messages', []))} messages")
            
            return conversation
            
        except Exception as e:
            logger.error(f"❌ Error getting conversation history: {str(e)}")
            return None


# Global instance
conversation_history_service = ConversationHistoryService()


# Convenience functions
def save_user_message(user_id: str, content: str, agent_id: Optional[str] = None, session_id: Optional[str] = None) -> bool:
    """Save a user message to conversation history"""
    return conversation_history_service.save_message(user_id, 'user', content, agent_id, session_id)


def save_assistant_message(user_id: str, content: str, agent_id: Optional[str] = None, session_id: Optional[str] = None) -> bool:
    """Save an assistant message to conversation history"""
    return conversation_history_service.save_message(user_id, 'assistant', content, agent_id, session_id)


def get_conversation_history(user_id: str, agent_id: Optional[str] = None) -> Optional[Dict]:
    """Get conversation history for a user and optional agent"""
    return conversation_history_service.get_conversation_history(user_id, agent_id)
