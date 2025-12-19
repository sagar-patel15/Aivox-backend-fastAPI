"""
Intent Detection Module - Event-Driven Architecture
Detects actionable intents from user messages using lightweight AI classification
"""

import os
import logging
from typing import Dict, Any, Optional
from datetime import datetime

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


class IntentDetector:
    """
    Lightweight intent detector using AI classification
    
    Detects if user message contains actionable intent that requires automation.
    Returns intent event or None.
    """
    
    def __init__(self):
        self.openai_client = openai_client
        
        # Define actionable intents that trigger automation
        # These are domain-agnostic and can be customized
        self.actionable_intents = [
            "booking",           # Book flight, hotel, appointment, etc.
            "reservation",       # Reserve table, room, etc.
            "ticket_creation",   # Create support ticket, issue, etc.
            "order_placement",   # Place order, purchase, etc.
            "schedule",          # Schedule meeting, call, etc.
            "cancellation",      # Cancel order, booking, etc.
            "refund",           # Request refund, return, etc.
            "payment",          # Process payment, transaction, etc.
            "registration",     # Register account, sign up, etc.
            "update_info",     # Update address, profile, etc.
            "track",            # Track shipment, order, etc.
            "connect_external", # Connect to CRM, external system, etc.
        ]
    
    def detect_intent_event(self, user_message: str, context: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """
        Detects if user message contains actionable intent
        
        Args:
            user_message: User's input text
            context: Optional context (session_id, agent_id, user_id, etc.)
            
        Returns:
            Intent event dictionary or None if no intent detected
            
        Intent Event Format:
        {
            'type': 'intent_detected',
            'intent': 'booking',
            'message': 'original user message',
            'confidence': 0.95,
            'timestamp': '2025-12-16T15:01:42+05:30',
            'context': {...}
        }
        """
        try:
            if not self.openai_client:
                logger.warning("⚠️ OpenAI client not available, cannot detect intent")
                return None
            
            if not user_message or not user_message.strip():
                return None
            
            logger.info(f"🔍 Detecting intent for: '{user_message[:60]}...'")
            
            # Create intent classification prompt
            intents_list = ", ".join([f'"{intent}"' for intent in self.actionable_intents])
            classification_prompt = f"""Analyze if the user's message contains ANY actionable intent that requires external automation.

Actionable intents: {intents_list}

User message: "{user_message}"

Does this message require external automation (booking, creating tickets, processing orders, etc.)?

Consider:
- Direct requests (e.g., "book a flight", "create a ticket")
- Implied actions (e.g., "I need to fly to Paris" → booking intent)
- Natural variations (e.g., "reserve" = "book", "purchase" = "order")

Response format: Reply with ONLY "YES" or "NO"
"""
            
            # Quick OpenAI call for intent classification
            response = self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are an intent classifier. Reply with only YES or NO."},
                    {"role": "user", "content": classification_prompt}
                ],
                max_tokens=5,
                temperature=0
            )
            
            classification = response.choices[0].message.content.strip().upper()
            
            if classification == "YES":
                # Determine specific intent type
                intent_type = self._classify_intent_type(user_message)
                
                # Create intent event
                intent_event = {
                    'type': 'intent_detected',
                    'intent': intent_type,
                    'message': user_message,
                    'confidence': 0.9,  # High confidence from AI classification
                    'timestamp': datetime.utcnow().isoformat(),
                    'context': context or {}
                }
                
                logger.info(f"✅ Intent detected: {intent_type}")
                logger.info(f"📦 Intent event: {intent_event}")
                
                return intent_event
            else:
                logger.info(f"⏭️ No actionable intent detected")
                return None
                
        except Exception as e:
            logger.error(f"❌ Error detecting intent: {str(e)}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return None
    
    def _classify_intent_type(self, user_message: str) -> str:
        """
        Classify the specific type of intent
        
        Args:
            user_message: User's input text
            
        Returns:
            Intent type string (e.g., 'booking', 'ticket_creation')
        """
        try:
            # Use simple keyword matching for speed
            message_lower = user_message.lower()
            
            # Check for specific intent keywords
            if any(word in message_lower for word in ['book', 'booking', 'reserve', 'reservation']):
                return 'booking'
            elif any(word in message_lower for word in ['ticket', 'issue', 'support', 'help desk']):
                return 'ticket_creation'
            elif any(word in message_lower for word in ['order', 'purchase', 'buy']):
                return 'order_placement'
            elif any(word in message_lower for word in ['schedule', 'appointment', 'meeting']):
                return 'schedule'
            elif any(word in message_lower for word in ['cancel', 'cancellation']):
                return 'cancellation'
            elif any(word in message_lower for word in ['refund', 'return']):
                return 'refund'
            elif any(word in message_lower for word in ['pay', 'payment', 'transaction']):
                return 'payment'
            elif any(word in message_lower for word in ['track', 'tracking', 'shipment']):
                return 'track'
            elif any(word in message_lower for word in ['update', 'change', 'modify']):
                return 'update_info'
            else:
                return 'general_action'
                
        except Exception as e:
            logger.error(f"❌ Error classifying intent type: {str(e)}")
            return 'general_action'


# Global instance
intent_detector = IntentDetector()


# Convenience function
def detect_intent(user_message: str, context: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Detect intent event from user message"""
    return intent_detector.detect_intent_event(user_message, context)
