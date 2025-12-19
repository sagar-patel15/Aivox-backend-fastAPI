"""
Intent State Manager - Tracks Active Intents Across Conversation Turns
Maintains intent state until all required information is collected
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class IntentState:
    """
    Represents an active intent with required slots
    """
    
    def __init__(self, intent_type: str, required_fields: List[str], field_definitions: List[Dict[str, Any]], session_id: str, original_message: str = ""):
        self.intent_type = intent_type
        self.required_fields = required_fields  # List of field names
        self.field_definitions = field_definitions  # Full field definitions with types
        self.collected_slots = {}
        self.session_id = session_id
        self.original_message = original_message  # Store the original message that triggered intent
        self.conversation_messages = [original_message] if original_message else []  # Track all messages
        self.created_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()
        self.message_count = 0
    
    def is_complete(self) -> bool:
        """Check if all required fields are collected"""
        # If no fields are pre-defined, check if we have collected ANY slots
        if not self.required_fields:
            # For dynamic collection: complete when we have at least one slot
            return len(self.collected_slots) > 0
        # Check if all required fields have been collected
        return all(field in self.collected_slots for field in self.required_fields)
    
    def get_missing_slots(self) -> List[str]:
        """Get list of slots that are still missing"""
        return [slot for slot in self.required_fields if slot not in self.collected_slots]
    
    def update_slot(self, slot_name: str, value: Any):
        """Update a slot value"""
        self.collected_slots[slot_name] = value
        self.updated_at = datetime.utcnow()
        logger.info(f"✅ Slot updated: {slot_name} = {value}")
    
    def add_message(self, message: str):
        """Add a message to conversation history"""
        self.conversation_messages.append(message)
        self.message_count += 1
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            'intent_type': self.intent_type,
            'required_fields': self.required_fields,
            'field_definitions': self.field_definitions,
            'collected_slots': self.collected_slots,
            'session_id': self.session_id,
            'original_message': self.original_message,
            'conversation_messages': self.conversation_messages,
            'is_complete': self.is_complete(),
            'missing_slots': self.get_missing_slots(),
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'message_count': self.message_count
        }


class IntentStateManager:
    """
    Manages active intent states across sessions
    Uses dynamic field definitions from agent configuration
    """
    
    # Intent timeout (if no activity for this duration, intent expires)
    INTENT_TIMEOUT_MINUTES = 15
    
    def __init__(self):
        self.active_intents: Dict[str, IntentState] = {}  # session_id -> IntentState
    
    def create_intent(self, intent_type: str, session_id: str, field_definitions: List[Dict[str, Any]], original_message: str = "", initial_slots: Optional[Dict[str, Any]] = None) -> IntentState:
        """
        Create a new active intent for a session with dynamic field definitions
        
        Args:
            intent_type: Type of intent (e.g., 'booking')
            session_id: Session identifier
            field_definitions: List of field definitions from agent config
            original_message: The original message that triggered the intent
            initial_slots: Optional initial slot values
            
        Returns:
            IntentState object
        """
        # Extract field names from definitions
        required_fields = [field['name'] for field in field_definitions]
        
        # Create intent state with original message and field definitions
        intent_state = IntentState(intent_type, required_fields, field_definitions, session_id, original_message)
        
        # Add initial slots if provided
        if initial_slots:
            for slot_name, value in initial_slots.items():
                if slot_name in required_fields:
                    intent_state.update_slot(slot_name, value)
        
        # Store in active intents
        self.active_intents[session_id] = intent_state
        
        logger.info(f"🎯 Created active intent: {intent_type} for session {session_id}")
        logger.info(f"📋 Required fields: {required_fields}")
        logger.info(f"📦 Initial slots: {initial_slots or {}}")
        
        return intent_state
    
    def get_active_intent(self, session_id: str) -> Optional[IntentState]:
        """
        Get active intent for a session
        
        Args:
            session_id: Session identifier
            
        Returns:
            IntentState or None if no active intent
        """
        intent_state = self.active_intents.get(session_id)
        
        if intent_state:
            # Check if intent has expired
            time_since_update = datetime.utcnow() - intent_state.updated_at
            if time_since_update > timedelta(minutes=self.INTENT_TIMEOUT_MINUTES):
                logger.warning(f"⏰ Intent expired for session {session_id} (inactive for {time_since_update})")
                self.clear_intent(session_id)
                return None
        
        return intent_state
    
    def update_intent_slots(self, session_id: str, user_message: str, extracted_slots: Dict[str, Any]) -> Optional[IntentState]:
        """
        Update slots for active intent and track message
        
        Args:
            session_id: Session identifier
            user_message: The user's message
            extracted_slots: Dictionary of slot names and values
            
        Returns:
            Updated IntentState or None
        """
        intent_state = self.get_active_intent(session_id)
        
        if not intent_state:
            logger.warning(f"⚠️ No active intent for session {session_id}")
            return None
        
        # Add message to conversation
        intent_state.add_message(user_message)
        
        # Update slots
        for slot_name, value in extracted_slots.items():
            # If no required fields defined, accept all extracted slots (dynamic collection)
            # Otherwise, only accept slots that are in required_fields
            if not intent_state.required_fields or slot_name in intent_state.required_fields:
                intent_state.update_slot(slot_name, value)
        
        logger.info(f"📊 Intent progress: {len(intent_state.collected_slots)}/{len(intent_state.required_fields)} fields filled")
        logger.info(f"✅ Collected: {list(intent_state.collected_slots.keys())}")
        logger.info(f"❓ Missing: {intent_state.get_missing_slots()}")
        
        # Check if complete
        if intent_state.is_complete():
            logger.info(f"🎉 Intent complete! All slots collected for session {session_id}")
        
        return intent_state
    
    def is_intent_active(self, session_id: str) -> bool:
        """
        Check if there's an active intent for a session
        
        Args:
            session_id: Session identifier
            
        Returns:
            True if intent is active, False otherwise
        """
        intent_state = self.get_active_intent(session_id)
        return intent_state is not None and not intent_state.is_complete()
    
    def clear_intent(self, session_id: str):
        """
        Clear active intent for a session
        
        Args:
            session_id: Session identifier
        """
        if session_id in self.active_intents:
            intent_type = self.active_intents[session_id].intent_type
            del self.active_intents[session_id]
            logger.info(f"🗑️ Cleared intent '{intent_type}' for session {session_id}")
    
    def get_intent_context(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get full intent context for a session
        
        Args:
            session_id: Session identifier
            
        Returns:
            Dictionary with intent context or None
        """
        intent_state = self.get_active_intent(session_id)
        
        if not intent_state:
            return None
        
        return intent_state.to_dict()


# Global instance
intent_state_manager = IntentStateManager()


# Convenience functions
def create_intent(intent_type: str, session_id: str, field_definitions: List[Dict[str, Any]], original_message: str = "", initial_slots: Optional[Dict[str, Any]] = None) -> IntentState:
    """Create a new active intent with dynamic field definitions"""
    return intent_state_manager.create_intent(intent_type, session_id, field_definitions, original_message, initial_slots)


def get_active_intent(session_id: str) -> Optional[IntentState]:
    """Get active intent for session"""
    return intent_state_manager.get_active_intent(session_id)


def update_intent_slots(session_id: str, user_message: str, extracted_slots: Dict[str, Any]) -> Optional[IntentState]:
    """Update slots for active intent"""
    return intent_state_manager.update_intent_slots(session_id, user_message, extracted_slots)


def is_intent_active(session_id: str) -> bool:
    """Check if intent is active"""
    return intent_state_manager.is_intent_active(session_id)


def clear_intent(session_id: str):
    """Clear active intent"""
    intent_state_manager.clear_intent(session_id)


def get_intent_context(session_id: str) -> Optional[Dict[str, Any]]:
    """Get intent context"""
    return intent_state_manager.get_intent_context(session_id)
