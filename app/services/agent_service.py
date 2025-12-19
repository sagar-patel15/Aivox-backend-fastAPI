"""
Agent Management Service
Handles CRUD operations for AI agents in MongoDB
"""

from app.core.database import get_database
from datetime import datetime
from bson.objectid import ObjectId
import logging
import time

logger = logging.getLogger(__name__)

class AgentService:
    """Service for managing AI agents in MongoDB"""
    
    def __init__(self):
        self.db = get_database()
        self.agents_col = self.db['agents']
        self.conversations_col = self.db['conversations']
        self.messages_col = self.db['messages']  # NEW: Separate messages collection
    
    def create_agent(self, name, prompt, is_active=True, user_id=None):
        """
        Create a new agent with prompt stored directly
        
        Args:
            name: Agent name (unique per user)
            prompt: The prompt text
            is_active: Whether agent is active
            user_id: ID of the user creating the agent
        
            
        Returns:
            Agent document with _id
        """
        try:
            # print("\n=== AGENT CREATION REQUEST ===")
            # print(f"🔹 Name: {name}")
            # print(f"🔹 Prompt: {prompt[:100]}..." if len(prompt) > 100 else f"🔹 Prompt: {prompt}")
            # print(f"🔹 Is Active: {is_active}")
            # print(f"🔹 User ID: {user_id}")
            # print("=============================\n")
            
            # Keep user_id as string (don't convert to ObjectId)
            # if user_id and isinstance(user_id, str):
            #     user_id = ObjectId(user_id)
            
            # Check if agent already exists for this user (only non-deleted agents)
            query = {'name': name, 'deletedAt': None}
            if user_id:
                query['user_id'] = user_id
            
            existing = self.agents_col.find_one(query)
            if existing:
                logger.warning(f"⚠️ Agent '{name}' already exists for this user")
                return None

            # Create agent with prompt stored directly (no separate prompt document)
            agent = {
                'name': name,
                'prompt': prompt,  # Store prompt text directly in agent
                'is_active': is_active,
                'user_id': user_id,  # Link agent to user
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
                'deletedAt': None  # Soft-delete flag: null means not deleted
            }
            
            result = self.agents_col.insert_one(agent)
            agent['_id'] = result.inserted_id
            logger.info(f"✅ Agent '{name}' created successfully for user {user_id}")
            print("✅ Agent created successfully")
            print(f"Agent ID: {agent['_id']}")
            return agent
            
        except Exception as e:
            logger.error(f"❌ Error creating agent: {str(e)}")
            print(f"\n❌ ERROR IN CREATE_AGENT: {str(e)}")
            print(f"Error type: {type(e).__name__}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            return None
    
    def get_all_agents(self, active_only=True, user_id=None, limit=10, offset=0, search_name=None):
        """
        Get all agents (only non-deleted agents) with pagination and search
        
        Args:
            active_only: Return only active agents
            user_id: Optional user ID to filter agents by user
            limit: Number of results to return (default 10)
            offset: Number of results to skip (default 0)
            search_name: Optional search string to filter by agent name
            
        Returns:
            Dictionary with agents list and total count
        """
        try:
            # Always filter out deleted agents (deletedAt is null)
            query = {'deletedAt': None}
            if active_only:
                query['is_active'] = True
            
            # If user_id provided, filter by user (keep as string)
            if user_id:
                # Don't convert to ObjectId - keep as string
                # if isinstance(user_id, str):
                #     user_id = ObjectId(user_id)
                query['user_id'] = user_id
            
            # If search_name provided, add regex search (case-insensitive)
            if search_name:
                query['name'] = {'$regex': search_name, '$options': 'i'}
            
            # Get total count for pagination
            total_count = self.agents_col.count_documents(query)
            
            # Get agents with limit and offset
            agents = list(self.agents_col.find(query).skip(offset).limit(limit))
            
            # Convert ObjectIds to strings for JSON serialization
            for agent in agents:
                agent['_id'] = str(agent['_id'])
                if agent.get('user_id'):
                    agent['user_id'] = str(agent['user_id'])
            
            logger.info(f"✅ Retrieved {len(agents)} agents (total: {total_count})")
            return {
                'agents': agents,
                'total': total_count,
                'limit': limit,
                'offset': offset
            }
            
        except Exception as e:
            logger.error(f"❌ Error fetching agents: {str(e)}")
            return {
                'agents': [],
                'total': 0,
                'limit': limit,
                'offset': offset
            }
    
    def get_agent_by_id(self, agent_id):
        """
        Get agent by ID (only if not deleted)
        
        Args:
            agent_id: Agent ObjectId or string
            
        Returns:
            Agent document or None
        """
        try:
            if isinstance(agent_id, str):
                agent_id = ObjectId(agent_id)
            
            # Only return agent if not deleted (deletedAt is null)
            agent = self.agents_col.find_one({'_id': agent_id, 'deletedAt': None})
            if agent:
                agent['_id'] = str(agent['_id'])
                if agent.get('user_id'):
                    agent['user_id'] = str(agent['user_id'])
                logger.info(f"✅ Retrieved agent: {agent['name']}")
            return agent
            
        except Exception as e:
            logger.error(f"❌ Error fetching agent: {str(e)}")
            return None
    
    def get_agent_by_name(self, name):
        """
        Get agent by name (only if not deleted)
        
        Args:
            name: Agent name
            
        Returns:
            Agent document or None
        """
        try:
            # Only return agent if not deleted (deletedAt is null)
            agent = self.agents_col.find_one({'name': name, 'deletedAt': None})
            if agent:
                agent['_id'] = str(agent['_id'])
                if agent.get('user_id'):
                    agent['user_id'] = str(agent['user_id'])
                logger.info(f"✅ Retrieved agent: {name}")
            return agent
            
        except Exception as e:
            logger.error(f"❌ Error fetching agent by name: {str(e)}")
            return None
    
    def update_agent(self, agent_id, user_id=None, is_admin=False, **kwargs):
        """
        Update agent (only prompt can be updated)
        
        Args:
            agent_id: Agent ObjectId or string
            user_id: ID of the user making the request
            is_admin: Whether user is admin
            **kwargs: Fields to update (only 'prompt' is allowed)
            
        Returns:
            Updated agent document or None
        """
        try:
            if isinstance(agent_id, str):
                agent_id = ObjectId(agent_id)
            
            # Keep user_id as string (don't convert to ObjectId)
            # if user_id and isinstance(user_id, str):
            #     user_id = ObjectId(user_id)
            
            # Extract prompt if provided
            prompt = kwargs.pop('prompt', None)
            
            # Don't allow updating any other fields
            kwargs.clear()
            kwargs['updated_at'] = datetime.utcnow()
            
            # Build query - check ownership unless admin
            query = {'_id': agent_id, 'deletedAt': None}
            if user_id and not is_admin:
                query['user_id'] = user_id
            
            # If prompt is provided, store it directly in agent
            if prompt:
                kwargs['prompt'] = prompt

            
            # Only update if agent is not deleted (deletedAt is null) and user owns it (or is admin)
            result = self.agents_col.find_one_and_update(
                query,
                {'$set': kwargs},
                return_document=True
            )
            
            if result:
                result['_id'] = str(result['_id'])
                if result.get('user_id'):
                    result['user_id'] = str(result['user_id'])
                logger.info(f"✅ Agent updated successfully")
                print(f"✅ Agent updated successfully")
            return result
            
        except Exception as e:
            logger.error(f"❌ Error updating agent: {str(e)}")
            print(f"\n❌ ERROR IN UPDATE_AGENT: {str(e)}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            return None
    
    def delete_agent(self, agent_id, user_id=None, is_admin=False):
        """
        Delete agent (soft delete - set deletedAt to current timestamp)
        Also deletes the associated prompt document
        
        Args:
            agent_id: Agent ObjectId or string
            user_id: ID of the user making the request
            is_admin: Whether user is admin
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if isinstance(agent_id, str):
                agent_id = ObjectId(agent_id)
            
            # Keep user_id as string (don't convert to ObjectId)
            # if user_id and isinstance(user_id, str):
            #     user_id = ObjectId(user_id)
            
            # Build query - check ownership unless admin
            query = {'_id': agent_id, 'deletedAt': None}
            if user_id and not is_admin:
                query['user_id'] = user_id
            
            # Check if agent exists
            agent = self.agents_col.find_one(query)
            if not agent:
                logger.warning(f"⚠️ Agent not found, already deleted, or you don't have permission")
                return False
            
            # Soft delete: set deletedAt to current timestamp
            result = self.agents_col.update_one(
                query,  # Only delete if not already deleted and user owns it
                {'$set': {'deletedAt': datetime.utcnow(), 'updated_at': datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                logger.info(f"✅ Agent soft-deleted successfully")
                return True
            return False
            
        except Exception as e:
            logger.error(f"❌ Error deleting agent: {str(e)}")
            return False
    
    def create_conversation(self, session_id, agent_id, user_id=None):
        """
        Create a new conversation for an agent
        Messages are now stored in a separate 'messages' collection
        
        Args:
            session_id: User session ID
            agent_id: Agent ObjectId or string
            user_id: Optional user identifier
            
        Returns:
            Conversation document with _id
        """
        try:
            # Keep agent_id as string (don't convert to ObjectId)
            # if isinstance(agent_id, str):
            #     agent_id = ObjectId(agent_id)
            
            conversation = {
                'session_id': session_id,
                'agent_id': agent_id,  # Store as STRING
                'user_id': user_id,
                # NO messages array - messages stored separately
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }
            
            result = self.conversations_col.insert_one(conversation)
            conversation['_id'] = result.inserted_id
            logger.info(f"✅ Conversation created for agent")
            return conversation
            
        except Exception as e:
            logger.error(f"❌ Error creating conversation: {str(e)}")
            return None
    
    def add_message_to_conversation(self, conversation_id, role, content):
        """
        Add message to conversation
        
        Args:
            conversation_id: Conversation ObjectId or string
            role: 'user' or 'assistant'
            content: Message content
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if isinstance(conversation_id, str):
                conversation_id = ObjectId(conversation_id)
            
            message = {
                'role': role,
                'content': content,
                'timestamp': datetime.utcnow()
            }
            
            result = self.conversations_col.update_one(
                {'_id': conversation_id},
                {
                    '$push': {'messages': message},
                    '$set': {'updated_at': datetime.utcnow()}
                }
            )
            
            return result.modified_count > 0
            
        except Exception as e:
            logger.error(f"❌ Error adding message to conversation: {str(e)}")
            return False
    
    
    def save_messages_to_collection(self, conversation_id, messages, end_timestamp=None):
        """
        Save messages to separate messages collection
        Stores conversation_id as string and all messages in a messages array
        Also generates and saves transcript as a system message
        
        Args:
            conversation_id: Conversation ObjectId or string
            messages: List of message dicts with 'role', 'content', and optional 'timestamp'
                     Example: [
                         {'role': 'user', 'content': 'Hello', 'timestamp': '...'},
                         {'role': 'assistant', 'content': 'Hi!'}
                     ]
            end_timestamp: Optional end timestamp for the conversation
            
        Returns:
            Dictionary with success status and transcript, or False on error
        """
        try:
            # Convert to string for storage
            if isinstance(conversation_id, ObjectId):
                conversation_id_str = str(conversation_id)
            else:
                conversation_id_str = conversation_id
            
            # Generate transcript from messages
            transcript_lines = []
            for msg in messages:
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')
                transcript_lines.append(f"{role}: {content}")
            
            transcript = "\n".join(transcript_lines)
            
            # Prepare the messages document with transcript as separate field
            messages_doc = {
                'conversation_id': conversation_id_str,  # Store as STRING
                'messages': messages,  # Store as ARRAY (without transcript)
                'transcript': transcript,  # Store transcript as SEPARATE FIELD
                'created_at': datetime.utcnow()
            }
            
            if end_timestamp:
                messages_doc['end_timestamp'] = end_timestamp
            
            # Use upsert to either insert or update the document for this conversation
            result = self.messages_col.update_one(
                {'conversation_id': conversation_id_str},
                {'$set': messages_doc},
                upsert=True
            )
            
            logger.info(f"✅ Saved {len(messages)} messages + transcript to messages collection for conversation {conversation_id_str}")
            
            # Update conversation's updated_at
            if isinstance(conversation_id, str):
                conversation_id = ObjectId(conversation_id)
            
            update_fields = {'updated_at': datetime.utcnow()}
            if end_timestamp:
                update_fields['end_timestamp'] = end_timestamp
            
            self.conversations_col.update_one(
                {'_id': conversation_id},
                {'$set': update_fields}
            )
            
            return {
                'success': True,
                'transcript': transcript
            }
            
        except Exception as e:
            logger.error(f"❌ Error saving messages to collection: {str(e)}")
            return False

    
    def get_conversation_history(self, conversation_id):
        """
        Get conversation history
        
        Args:
            conversation_id: Conversation ObjectId or string
            
        Returns:
            Conversation document or None
        """
        try:
            if isinstance(conversation_id, str):
                conversation_id = ObjectId(conversation_id)
            
            conversation = self.conversations_col.find_one({'_id': conversation_id})
            if conversation:
                conversation['_id'] = str(conversation['_id'])
                conversation['agent_id'] = str(conversation['agent_id'])
            return conversation
            
        except Exception as e:
            logger.error(f"❌ Error fetching conversation: {str(e)}")
            return None
    
    def get_session_conversations(self, session_id):
        """
        Get all conversations for a session
        
        Args:
            session_id: User session ID
            
        Returns:
            List of conversation documents
        """
        try:
            conversations = list(self.conversations_col.find({'session_id': session_id}))
            
            for conv in conversations:
                conv['_id'] = str(conv['_id'])
                conv['agent_id'] = str(conv['agent_id'])
            
            logger.info(f"✅ Retrieved {len(conversations)} conversations for session")
            return conversations
            
        except Exception as e:
            logger.error(f"❌ Error fetching session conversations: {str(e)}")
            return []
