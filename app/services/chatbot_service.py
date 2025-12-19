"""
Chatbot Service - Handles AI conversations with OpenAI GPT-3.5-turbo
Integrates with AWS Polly for text-to-speech
Supports multi-agent conversations with agent-specific prompts
"""

import os
import asyncio
import json
import base64
import logging
from typing import Optional, Dict, List, Any
import requests
from datetime import datetime

from app.core.database import get_database
from bson.objectid import ObjectId

# Import conversation history service for MongoDB persistence
from app.services.conversation_history_service import (
    save_user_message,
    save_assistant_message,
    conversation_history_service
)

# Import event-driven modules
from app.services.intent_detector import intent_detector
from app.services.automation_executor import automation_executor
from app.services.intent_state_manager import intent_state_manager
from app.services.slot_extractor import slot_extractor
from app.services.slot_normalizer import slot_normalizer

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import OpenAI
try:
    from openai import OpenAI
    api_key = os.getenv('OPENAI_API_KEY')
    if api_key:
        openai_client = OpenAI(api_key=api_key)
    else:
        logger.warning("⚠️ OPENAI_API_KEY not set")
        openai_client = None
except ImportError:
    logger.warning("⚠️ OpenAI library not installed")
    openai_client = None
except Exception as e:
    logger.warning(f"⚠️ Error initializing OpenAI: {str(e)}")
    openai_client = None

# Import AWS Polly
try:
    import boto3
    polly_client = boto3.client(
        'polly',
        region_name=os.getenv('AWS_DEFAULT_REGION', 'us-east-1'),
        aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
        aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
    )
except ImportError:
    logger.warning("⚠️ boto3 library not installed")
    polly_client = None


class ChatbotService:
    """Service for handling chatbot interactions via OpenAI API with Polly TTS"""
    
    def __init__(self):
        self.conversation_history = {}  # Store conversation history per session
        self.system_prompts = {}  # Store custom system prompts per session
        self.agent_conversations = {}  # Store conversation history per agent per session
        self.polly_client = polly_client
        self.default_system_prompt = "You are a helpful and friendly voice assistant specializing ONLY in Python. Greet users politely and keep responses concise (1–2 sentences) for speech output. Answer only questions related to Python, its frameworks, libraries, career scope, demand, or ecosystem. If the user asks anything outside Python, reply politely: Sorry, I can answer only Python-related questions because that's my specialty."
        
        # Import database for agent prompt fetching
        try:
            from app.core.database import get_database
            self.db = get_database()
        except Exception as e:
            logger.warning(f"⚠️ Database not available: {str(e)}")
            self.db = None
    
    async def process_transcript(self, transcript: str, voice_id: str = 'Joanna', session_id: Optional[str] = None, agent_id: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Process a transcript and generate a response with audio
        
        Args:
            transcript: User's input text
            voice_id: AWS Polly voice ID
            session_id: Session identifier
            agent_id: Optional agent identifier for multi-agent support
            user_id: Optional user identifier for conversation persistence
            
        Returns:
            Dictionary with response text, audio, and metadata
        """
        try:
            if agent_id:
                logger.info(f"🤖 Using agent: {agent_id}")
            
            # Get response from OpenAI
            response_text = await self._get_openai_response(transcript, session_id, agent_id, user_id)
            
            # Generate audio using Polly
            audio_base64, speech_marks_base64 = await self._generate_audio(response_text, voice_id)
            
            return {
                'success': True,
                'response_text': response_text,
                'audio_stream': audio_base64,
                'speech_marks': speech_marks_base64,
                'session_id': session_id,
                'agent_id': agent_id
            }
        except Exception as e:
            logger.error(f"❌ Error processing transcript: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'session_id': session_id,
                'agent_id': agent_id
            }
    
    def get_agent_prompt(self, agent_id: str) -> Optional[str]:
        """
        Get system prompt for an agent from MongoDB
        
        Args:
            agent_id: Agent identifier
            
        Returns:
            Agent-specific system prompt or None
        """
        try:
            logger.info(f"🔍 Getting agent prompt for agent_id: {agent_id}")
            
            if self.db is None:
                logger.warning("⚠️ Database not available")
                return None
            
            # Get agents collection
            agents_collection = self.db['agents']
            
            # Find agent by ID
            try:
                agent_obj_id = ObjectId(agent_id)
            except:
                agent_obj_id = agent_id
            
            agent = agents_collection.find_one({'_id': agent_obj_id})
            
            if not agent:
                logger.warning(f"⚠️ Agent not found: {agent_id}")
                return None
            
            # Get prompt directly from agent document
            prompt_text = agent.get('prompt')
            
            if prompt_text:
                logger.info(f"✅ Agent found: {agent.get('name')} - Using prompt from agent document")
                return prompt_text
            else:
                logger.warning(f"⚠️ No prompt found for agent: {agent_id}")
                return None
            
        except Exception as e:
            logger.error(f"❌ Error getting agent prompt: {str(e)}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return None
    
    def set_system_prompt(self, session_id: str, prompt: str):
        """Set custom system prompt for a session"""
        self.system_prompts[session_id] = prompt
        logger.info(f"✅ System prompt set for session {session_id}")
    
    def get_system_prompt(self, session_id: Optional[str] = None) -> str:
        """Get system prompt for a session"""
        if session_id and session_id in self.system_prompts:
            return self.system_prompts[session_id]
        return self.default_system_prompt
    
    # ===== REMOVED: Legacy preprocessing method =====
    # Old method: send_to_n8n_for_preprocessing() - removed in favor of event-driven architecture
    # def send_to_n8n_for_preprocessing(self, user_message: str, session_id: Optional[str] = None, agent_id: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
    #     """
    #     Send user message to n8n for preprocessing/validation before OpenAI
    #     
    #     Args:
    #         user_message: User's message
    #         session_id: Session identifier
    #         agent_id: Optional agent identifier
    #         user_id: Optional user identifier
    #         
    #     Returns:
    #         Dictionary with processed_message and metadata, or original message if n8n fails
    #     """
    #     n8n_enabled = os.getenv('N8N_PREPROCESSING_ENABLED', 'false').lower() == 'true'
    #     
    #     if not n8n_enabled:
    #         logger.info("⚠️ n8n preprocessing disabled, using original message")
    #         return {
    #             'success': True,
    #             'processed_message': user_message,
    #             'bypassed': True
    #         }
    #     
    #     n8n_url = os.getenv('N8N_PREPROCESSING_URL')
    #     
    #     if not n8n_url:
    #         logger.warning("⚠️ N8N_PREPROCESSING_URL not configured, using original message")
    #         return {
    #             'success': True,
    #             'processed_message': user_message,
    #             'bypassed': True
    #         }
    #     
    #     try:
    #         timeout = int(os.getenv('N8N_PREPROCESSING_TIMEOUT', '10'))
    #         
    #         payload = {
    #             'message': user_message,
    #             'session_id': session_id,
    #             'agent_id': agent_id,
    #             'user_id': user_id,
    #             'timestamp': datetime.utcnow().isoformat()
    #         }
    #         
    #         logger.info(f"📤 Sending message to n8n preprocessing: {n8n_url}")
    #         logger.info(f"📨 Payload: {payload}")
    #         
    #         response = requests.post(
    #             n8n_url,
    #             json=payload,
    #             timeout=timeout,
    #             headers={'Content-Type': 'application/json'}
    #         )
    #         
    #         if response.status_code == 200:
    #             result = response.json()
    #             processed_message = result.get('processed_message', user_message)
    #             
    #             logger.info(f"✅ n8n preprocessing successful")
    #             logger.info(f"📥 Processed message: {processed_message}")
    #             
    #             return {
    #                 'success': True,
    #                 'processed_message': processed_message,
    #                 'metadata': result.get('metadata', {}),
    #                 'bypassed': False
    #             }
    #         else:
    #             logger.warning(f"⚠️ n8n returned status {response.status_code}, using original message")
    #             return {
    #                 'success': True,
    #                 'processed_message': user_message,
    #                 'bypassed': True,
    #                 'error': f'n8n returned {response.status_code}'
    #             }
    #             
    #     except requests.Timeout:
    #         logger.error(f"⏱️ n8n preprocessing timeout after {timeout}s, using original message")
    #         return {
    #             'success': True,
    #             'processed_message': user_message,
    #             'bypassed': True,
    #             'error': 'Timeout'
    #         }
    #     except Exception as e:
    #         logger.error(f"❌ n8n preprocessing error: {str(e)}, using original message")
    #         return {
    #             'success': True,
    #             'processed_message': user_message,
    #             'bypassed': True,
    #             'error': str(e)
    #         }
    
    async def _get_openai_response(self, user_message: str, session_id: Optional[str] = None, agent_id: Optional[str] = None, user_id: Optional[str] = None) -> str:
        """
        Get response from OpenAI GPT-3.5-turbo
        Uses event-driven architecture for automation
        
        Args:
            user_message: User's message
            session_id: Session identifier
            agent_id: Optional agent identifier
            user_id: Optional user identifier for conversation persistence
            
        Returns:
            Response text from OpenAI
        """
        try:
            if not openai_client:
                raise Exception("OpenAI client not initialized")
            
            # ===== OPTIMIZED: LOCAL SLOT EXTRACTION + SINGLE N8N CALL =====
            logger.info(f"📨 User message: {user_message}")
            
            # Load agent configuration for field definitions
            agent_doc = None
            field_definitions = []
            if agent_id:
                from app.services.agent_service import AgentService
                agent_service = AgentService()
                agent_doc = agent_service.get_agent_by_id(agent_id)
                if agent_doc:
                    field_definitions = agent_doc.get('required_fields', [])
                    logger.info(f"📋 Loaded {len(field_definitions)} field definitions from agent config")
            
            # Step 1: Check if there's an active intent for this session
            active_intent = intent_state_manager.get_active_intent(session_id)
            
            automation_result = None
            
            if active_intent:
                # Intent is already active - extract slots locally
                logger.info(f"🔄 Active intent found: {active_intent.intent_type}")
                logger.info(f"📊 Progress: {len(active_intent.collected_slots)}/{len(active_intent.required_fields)} fields")
                logger.info(f"❓ Missing fields: {active_intent.get_missing_slots()}")
                
                # Extract slots from user message using AI (LOCAL - no N8N call)
                extracted_slots = slot_extractor.extract_slots(
                    user_message,
                    active_intent.field_definitions,  # Use field definitions
                    active_intent.get_missing_slots(),
                    active_intent.collected_slots
                )
                
                if extracted_slots:
                    # Update intent state with extracted slots and message
                    intent_state_manager.update_intent_slots(session_id, user_message, extracted_slots)
                    logger.info(f"📦 Locally extracted slots: {extracted_slots}")
                    
                    # Get updated intent state after extraction
                    active_intent = intent_state_manager.get_active_intent(session_id)
                else:
                    # Still track the message even if no slots extracted
                    active_intent.add_message(user_message)
                    logger.info(f"⏭️ No slots extracted from this message")
                
                # Check if all slots are now collected (using fresh intent state)
                if active_intent and active_intent.is_complete():
                    logger.info(f"🎉 All fields collected! Normalizing and calling N8N...")
                    
                    # Normalize slot values (convert 'tomorrow' to ISO dates, etc.)
                    normalized_slots = slot_normalizer.normalize_slots(
                        active_intent.collected_slots,
                        active_intent.field_definitions,  # Use field definitions
                        datetime.utcnow()
                    )
                    logger.info(f"🔧 Normalized slots: {normalized_slots}")
                    
                    # Create final event with ALL collected data
                    final_event = {
                        'type': 'intent_complete',
                        'intent': active_intent.intent_type,
                        'message': active_intent.original_message,  # Original message that triggered intent
                        'confidence': 0.95,  # High confidence since all slots collected
                        'collected_slots': normalized_slots,  # Use normalized slots
                        'conversation_messages': active_intent.conversation_messages,  # Full conversation
                        'timestamp': datetime.utcnow().isoformat(),
                        'context': {
                            'session_id': session_id,
                            'agent_id': agent_id,
                            'user_id': user_id
                        }
                    }
                    
                    # SINGLE N8N CALL with complete data
                    automation_result = automation_executor.handle_intent_event(final_event)
                    
                    if automation_result.get('success'):
                        logger.info(f"✅ N8N executed successfully with complete data")
                        logger.info(f"📦 N8N result: {automation_result.get('result')}")
                    else:
                        logger.warning(f"⚠️ N8N execution failed: {automation_result.get('error')}")
                    
                    # Clear intent state
                    intent_state_manager.clear_intent(session_id)
                    logger.info(f"🗑️ Intent cleared after N8N execution")
                    
                else:
                    # Still missing slots - let AI ask naturally based on agent prompt
                    logger.info(f"⏳ Intent still active, missing: {active_intent.get_missing_slots()}")
                    # Don't override response - let OpenAI generate natural follow-up
            
            else:
                # No active intent - detect new intent
                context = {
                    'session_id': session_id,
                    'agent_id': agent_id,
                    'user_id': user_id
                }
                
                intent_event = intent_detector.detect_intent_event(user_message, context)
                
                if intent_event:
                    # New intent detected - need field definitions
                    logger.info(f"🎯 New intent detected: {intent_event.get('intent')}")
                    
                    # Ensure we have field definitions
                    if not field_definitions:
                        logger.warning("⚠️ No field definitions found for agent. Using empty list.")
                        field_definitions = []
                    
                    # Create active intent state with original message and field definitions
                    intent_type = intent_event.get('intent')
                    original_message = user_message
                    new_intent = intent_state_manager.create_intent(
                        intent_type,
                        session_id,
                        field_definitions,  # Pass field definitions
                        original_message
                    )
                    
                    # Extract initial slots from the first message
                    initial_slots = slot_extractor.extract_slots(
                        user_message,
                        field_definitions,  # Use field definitions
                        new_intent.get_missing_slots(),
                        {}
                    )
                    
                    if initial_slots:
                        intent_state_manager.update_intent_slots(session_id, user_message, initial_slots)
                        logger.info(f"📦 Initial slots extracted: {initial_slots}")
                        
                        # Get updated intent state after extraction
                        new_intent = intent_state_manager.get_active_intent(session_id)
                    
                    # Check if already complete (all info in first message)
                    if new_intent.is_complete():
                        logger.info(f"🎉 All fields collected in first message! Normalizing and calling N8N...")
                        
                        # Normalize slot values
                        normalized_slots = slot_normalizer.normalize_slots(
                            new_intent.collected_slots,
                            field_definitions,  # Use field definitions
                            datetime.utcnow()
                        )
                        logger.info(f"🔧 Normalized slots: {normalized_slots}")
                        
                        final_event = {
                            'type': 'intent_complete',
                            'intent': new_intent.intent_type,
                            'message': new_intent.original_message,
                            'confidence': intent_event.get('confidence', 0.9),
                            'collected_slots': normalized_slots,  # Use normalized slots
                            'conversation_messages': new_intent.conversation_messages,
                            'timestamp': datetime.utcnow().isoformat(),
                            'context': context
                        }
                        
                        automation_result = automation_executor.handle_intent_event(final_event)
                        intent_state_manager.clear_intent(session_id)
                    else:
                        # Ask for first missing field - let AI handle naturally
                        logger.info(f"⏳ Starting field collection for: {new_intent.get_missing_slots()}")
                        # Don't override response - let OpenAI generate natural follow-up
                else:
                    logger.info("⏭️ No intent detected, proceeding with standard chat")
            
            # ===== END OPTIMIZED FLOW =====
            
            # Create agent-specific history key
            history_key = f"{session_id}_{agent_id}" if agent_id else session_id
            
            # Initialize agent-specific history if needed
            if history_key and history_key not in self.agent_conversations:
                self.agent_conversations[history_key] = []
            
            # Get system prompt
            system_prompt = None
            if agent_id:
                system_prompt = self.get_agent_prompt(agent_id)
                if system_prompt:
                    logger.info(f"✅ Using agent prompt: {system_prompt[:60]}...")
                else:
                    logger.warning(f"⚠️ Agent prompt not found for {agent_id}, using default")
            
            if not system_prompt:
                system_prompt = self.get_system_prompt(session_id)
                logger.info(f"📝 Using default/session prompt: {system_prompt[:60]}...")
            
            # Build messages list
            messages = [{"role": "system", "content": system_prompt}]
            logger.info(f"📋 System prompt set: {system_prompt[:60]}...")
            
            
            # Inject automation result if available (N8N webhook response)
            if automation_result and automation_result.get('success'):
                result_data = automation_result.get('result', {})
                
                # Check if N8N provided a direct output message
                if 'output' in result_data:
                    # N8N provided a user-facing message - use it directly
                    n8n_message = result_data['output']
                    context_message = (
                        f"The automation workflow has completed and provided this message for the user: \"{n8n_message}\". "
                        "You can use this message directly or rephrase it naturally while maintaining its meaning. "
                        "If the message is complete and appropriate, you may use it as-is."
                    )
                    logger.info(f"📨 N8N provided direct output message: {n8n_message}")
                else:
                    # N8N provided data - generate response from it
                    context_message = (
                        "The automation workflow has been executed successfully with the user's information. "
                        f"The workflow returned the following data: {json.dumps(result_data)}. "
                        "Use this information to generate a natural, friendly response to the user. "
                        "Confirm what was done and provide any relevant details from the workflow response."
                    )
                
                messages.append({"role": "system", "content": context_message})
                logger.info(f"✅ Injected N8N response into OpenAI context: {str(result_data)[:100]}...")
            elif automation_result and not automation_result.get('success'):
                # N8N failed - inform OpenAI to apologize and explain
                error_message = automation_result.get('error', 'Unknown error')
                context_message = (
                    f"The automation workflow encountered an error: {error_message}. "
                    "Politely inform the user that there was an issue processing their request "
                    "and offer to help them try again or provide alternative assistance."
                )
                messages.append({"role": "system", "content": context_message})
                logger.warning(f"⚠️ Injected N8N error into OpenAI context: {error_message}")
            
            # Inject intent context if active intent exists
            active_intent_check = intent_state_manager.get_active_intent(session_id)
            if active_intent_check and not active_intent_check.is_complete():
                # Add context about active intent and missing information
                intent_context = f"""ACTIVE INTENT: {active_intent_check.intent_type}
COLLECTED INFORMATION: {json.dumps(active_intent_check.collected_slots)}
STILL NEEDED: {', '.join(active_intent_check.get_missing_slots())}

Respond naturally according to your role. Ask for the missing information in a conversational way that fits your personality and the context of the conversation."""
                messages.append({"role": "system", "content": intent_context})
                logger.info(f"📋 Injected intent context: {active_intent_check.intent_type}, missing: {active_intent_check.get_missing_slots()}")
            
            # Add conversation history (excluding system messages)
            if history_key in self.agent_conversations:
                messages.extend(self.agent_conversations[history_key])
            
            # Add current user message
            messages.append({"role": "user", "content": user_message})
            
            logger.info(f"📨 Sending to OpenAI with {len(messages)} messages (including N8N context)")
            
            # Call OpenAI API
            logger.info(f"🔄 Preparing response...")
            logger.info(f"📤 Calling OpenAI with {len(messages)} messages")
            logger.info(f"📤 Sending to OpenAI: {user_message}")
            response = openai_client.chat.completions.create(
                model=os.getenv('OPENAI_MODEL', 'gpt-3.5-turbo'),
                messages=messages,
                max_tokens=int(os.getenv('OPENAI_MAX_TOKENS', '150')),
                temperature=float(os.getenv('OPENAI_TEMPERATURE', '0.7'))
            )
            
            response_text = response.choices[0].message.content.strip()
            logger.info(f"📥 OpenAI response: {response_text[:100]}...")
            
            # Update conversation history
            if history_key:
                # Add user message
                self.agent_conversations[history_key].append({
                    "role": "user",
                    "content": user_message
                })
                self.agent_conversations[history_key].append({
                    "role": "assistant",
                    "content": response_text
                })
                
                # Keep only last 20 messages
                if len(self.agent_conversations[history_key]) > 40:
                    self.agent_conversations[history_key] = self.agent_conversations[history_key][-40:]
            
            return response_text
            
        except Exception as e:
            logger.error(f"❌ Error getting OpenAI response: {str(e)}")
            raise
    
    async def _generate_audio(self, text: str, voice_id: str = 'Joanna') -> tuple:
        """
        Generate audio using AWS Polly
        
        Args:
            text: Text to convert to speech
            voice_id: AWS Polly voice ID
            
        Returns:
            Tuple of (audio_base64, speech_marks_base64)
        """
        try:
            if not polly_client:
                raise Exception("Polly client not initialized")
            
            logger.info(f"🔊 Generating audio with voice: {voice_id}")
            
            # Synthesize speech with speech marks
            response = polly_client.synthesize_speech(
                Text=text,
                OutputFormat='mp3',
                VoiceId=voice_id,
                Engine='neural'
            )
            
            # Get audio stream
            audio_stream = response['AudioStream'].read()
            audio_base64 = base64.b64encode(audio_stream).decode('utf-8')
            logger.info(f"✅ Audio generated: {len(audio_base64)} bytes (base64)")
            
            # Get speech marks
            response_marks = polly_client.synthesize_speech(
                Text=text,
                OutputFormat='json',
                VoiceId=voice_id,
                Engine='neural',
                SpeechMarkTypes=['word']
            )
            
            marks_stream = response_marks['AudioStream'].read()
            speech_marks_base64 = base64.b64encode(marks_stream).decode('utf-8')
            logger.info(f"✅ Speech marks generated: {len(speech_marks_base64)} bytes (base64)")
            
            return audio_base64, speech_marks_base64
            
        except Exception as e:
            logger.error(f"❌ Error generating audio: {str(e)}")
            return '', ''
    
    def send_message_to_n8n(self, user_message: str, session_id: Optional[str] = None, agent_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Send user message to n8n webhook
        
        Args:
            user_message: User's message
            session_id: Session identifier
            agent_id: Optional agent identifier
            
        Returns:
            Response from n8n or error
        """
        try:
            n8n_url = os.getenv('N8N_WEBHOOK_URL')
            if not n8n_url or not os.getenv('N8N_ENABLED', 'false').lower() == 'true':
                logger.info("ℹ️ n8n integration disabled")
                return {'success': False, 'message': 'n8n disabled'}
            
            payload = {
                "session_id": session_id,
                "message": user_message,
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "user",
                "agent_id": agent_id
            }
            
            logger.info(f"📤 Sending message to n8n: {user_message[:50]}...")
            
            import requests
            response = requests.post(
                n8n_url,
                json=payload,
                timeout=int(os.getenv('N8N_TIMEOUT', 5))
            )
            
            if response.status_code == 200:
                logger.info("✅ Message sent to n8n successfully")
                return {'success': True}
            else:
                logger.warning(f"⚠️ n8n returned status {response.status_code}")
                return {'success': False, 'status': response.status_code}
                
        except Exception as e:
            logger.error(f"❌ Error sending to n8n: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def send_response_to_n8n(self, response_text: str, session_id: Optional[str] = None, agent_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Send bot response to n8n webhook
        
        Args:
            response_text: Bot's response
            session_id: Session identifier
            agent_id: Optional agent identifier
            
        Returns:
            Response from n8n or error
        """
        try:
            n8n_url = os.getenv('N8N_WEBHOOK_URL')
            if not n8n_url or not os.getenv('N8N_ENABLED', 'false').lower() == 'true':
                logger.info("ℹ️ n8n integration disabled")
                return {'success': False, 'message': 'n8n disabled'}
            
            payload = {
                "session_id": session_id,
                "message": response_text,
                "timestamp": datetime.utcnow().isoformat(),
                "message_type": "assistant",
                "agent_id": agent_id
            }
            
            logger.info(f"📤 Sending response to n8n: {response_text[:50]}...")
            
            import requests
            response = requests.post(
                n8n_url,
                json=payload,
                timeout=int(os.getenv('N8N_TIMEOUT', 5))
            )
            
            if response.status_code == 200:
                logger.info("✅ Response sent to n8n successfully")
                return {'success': True}
            else:
                logger.warning(f"⚠️ n8n returned status {response.status_code}")
                return {'success': False, 'status': response.status_code}
                
        except Exception as e:
            logger.error(f"❌ Error sending to n8n: {str(e)}")
            return {'success': False, 'error': str(e)}


# Global instance
chatbot_service = ChatbotService()


# Convenience functions
async def get_chatbot_response(transcript: str, voice_id: str = 'Joanna', session_id: Optional[str] = None, agent_id: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
    """Get chatbot response for a transcript"""
    return await chatbot_service.process_transcript(transcript, voice_id, session_id, agent_id, user_id)


async def process_text_message(text: str, voice_id: str = 'Joanna', session_id: Optional[str] = None, agent_id: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
    """Process a text message"""
    return await chatbot_service.process_transcript(text, voice_id, session_id, agent_id, user_id)


def send_message_to_n8n(user_message: str, session_id: Optional[str] = None, agent_id: Optional[str] = None) -> Dict[str, Any]:
    """Send message to n8n"""
    return chatbot_service.send_message_to_n8n(user_message, session_id, agent_id)


def send_response_to_n8n(response_text: str, session_id: Optional[str] = None, agent_id: Optional[str] = None) -> Dict[str, Any]:
    """Send response to n8n"""
    return chatbot_service.send_response_to_n8n(response_text, session_id, agent_id)


def decode_response_speech_marks(speech_marks_base64: str) -> List[Dict[str, Any]]:
    """
    Decode base64-encoded speech marks from Polly
    
    Args:
        speech_marks_base64: Base64-encoded speech marks JSON
        
    Returns:
        List of speech mark dictionaries
    """
    try:
        # Decode base64
        speech_marks_json = base64.b64decode(speech_marks_base64).decode('utf-8')
        
        # Parse JSON lines
        marks = []
        for line in speech_marks_json.strip().split('\n'):
            if line:
                marks.append(json.loads(line))
        
        logger.info(f"✅ Decoded {len(marks)} speech marks")
        return marks
        
    except Exception as e:
        logger.error(f"❌ Error decoding speech marks: {str(e)}")
        return []
