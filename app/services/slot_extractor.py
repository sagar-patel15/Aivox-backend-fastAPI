"""
Slot Extractor - Extracts slot values from user messages using AI
Enables local slot collection without calling N8N on every turn
"""

import os
import logging
from typing import Dict, Any, Optional, List
import json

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


class SlotExtractor:
    """
    Extracts slot values from user messages using AI
    """
    
    def __init__(self):
        self.openai_client = openai_client
    
    def extract_slots(self, user_message: str, field_definitions: List[Dict[str, Any]], missing_fields: List[str], collected_slots: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract slot values from user message using AI with field definitions
        
        Args:
            user_message: User's input text
            field_definitions: List of field definitions with name, type, description
            missing_fields: List of fields that are still needed
            collected_slots: Dictionary of already collected slots
            
        Returns:
            Dictionary of extracted slot values
        """
        try:
            if not self.openai_client:
                logger.warning("⚠️ OpenAI client not available")
                return {}
            
            logger.info(f"🔍 Extracting slots from: '{user_message[:60]}...'")
            logger.info(f"📋 Missing fields: {missing_fields}")
            
            # Build field descriptions for extraction
            field_descriptions = []
            for field_def in field_definitions:
                if field_def['name'] in missing_fields:
                    desc = f"- {field_def['name']} ({field_def.get('type', 'string')}): {field_def.get('description', 'No description')}"
                    field_descriptions.append(desc)
            
            # Create extraction prompt
            extraction_prompt = f"""You are a slot extraction assistant. Extract information from the user's message.

Fields to extract:
{chr(10).join(field_descriptions)}

Already collected: {json.dumps(collected_slots)}

User message: "{user_message}"

Extract any of the missing field values from the message. Use EXACT field names from the list above.
Return ONLY a JSON object with the extracted fields.

Examples:
- If message is "john@example.com" and missing Email → {{"Email": "john@example.com"}}
- If message is "Tomorrow at 2 PM" and missing Appointment_Timestamp → {{"Appointment_Timestamp": "tomorrow at 2 PM"}}
- If message is "John Smith" and missing Patient_Name → {{"Patient_Name": "John Smith"}}
- If no fields can be extracted → {{}}

Return ONLY valid JSON with exact field names, nothing else.
"""
            
            # Call OpenAI for slot extraction
            response = self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a slot extraction assistant. Return only valid JSON."},
                    {"role": "user", "content": extraction_prompt}
                ],
                max_tokens=150,
                temperature=0
            )
            
            result_text = response.choices[0].message.content.strip()
            
            # Parse JSON response
            try:
                extracted_slots = json.loads(result_text)
                
                if extracted_slots:
                    logger.info(f"✅ Extracted slots: {extracted_slots}")
                else:
                    logger.info(f"⏭️ No slots extracted from message")
                
                return extracted_slots
                
            except json.JSONDecodeError:
                logger.error(f"❌ Failed to parse JSON: {result_text}")
                return {}
                
        except Exception as e:
            logger.error(f"❌ Error extracting slots: {str(e)}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return {}
    
    def generate_prompt_for_missing_slot(self, intent_type: str, missing_slot: str, collected_slots: Dict[str, Any]) -> str:
        """
        Generate a conversational prompt asking for the next missing slot
        
        Args:
            intent_type: Type of intent
            missing_slot: The slot we need to collect
            collected_slots: Already collected slots
            
        Returns:
            Prompt string to ask user for the missing information
        """
        # Slot-specific prompts
        slot_prompts = {
            'email': "What's your email address?",
            'date': "What date would you like?",
            'time': "What time works for you?",
            'service_type': "What type of service do you need?",
            'issue_description': "Can you describe the issue?",
            'priority': "What's the priority level? (low, medium, high)",
            'product': "Which product are you interested in?",
            'quantity': "How many would you like?",
            'address': "What's the delivery address?",
            'order_id': "What's your order ID?",
            'reason': "Can you tell me the reason?",
            'amount': "What's the amount?",
            'payment_method': "How would you like to pay?",
            'meeting_type': "What type of meeting is this?",
            'field_to_update': "Which field would you like to update?",
            'new_value': "What's the new value?",
        }
        
        return slot_prompts.get(missing_slot, f"Please provide your {missing_slot.replace('_', ' ')}")


# Global instance
slot_extractor = SlotExtractor()


# Convenience function
def extract_slots(user_message: str, field_definitions: List[Dict[str, Any]], missing_fields: List[str], collected_slots: Dict[str, Any]) -> Dict[str, Any]:
    """Extract slots from user message using field definitions"""
    return slot_extractor.extract_slots(user_message, field_definitions, missing_fields, collected_slots)


def generate_slot_prompt(intent_type: str, missing_slot: str, collected_slots: Dict[str, Any]) -> str:
    """Generate prompt for missing slot"""
    return slot_extractor.generate_prompt_for_missing_slot(intent_type, missing_slot, collected_slots)
