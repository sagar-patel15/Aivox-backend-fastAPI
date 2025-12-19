"""
Slot Normalizer - Converts raw slot values to standardized formats
Handles date/time normalization, string cleaning, and value standardization
"""

import os
import logging
import json
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
import re

logger = logging.getLogger(__name__)

# Import OpenAI for smart date/time parsing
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


class SlotNormalizer:
    """
    Normalizes slot values to standardized formats
    """
    
    def __init__(self):
        self.openai_client = openai_client
    
    def normalize_slots(self, slots: Dict[str, Any], field_definitions: List[Dict[str, Any]], current_time: Optional[datetime] = None) -> Dict[str, Any]:
        """
        Normalize all slot values to standardized formats using field definitions
        
        Args:
            slots: Dictionary of raw slot values
            field_definitions: List of field definitions with type information
            current_time: Current datetime (for relative date/time conversion)
            
        Returns:
            Dictionary of normalized slot values
        """
        if current_time is None:
            current_time = datetime.now()
        
        # Create field type lookup
        field_types = {field['name']: field.get('type', 'string') for field in field_definitions}
        
        normalized = {}
        
        for field_name, raw_value in slots.items():
            try:
                # Get field type from definitions
                field_type = field_types.get(field_name, 'string')
                
                # Normalize based on field type
                if field_type in ['datetime', 'timestamp']:
                    normalized[field_name] = self._normalize_datetime(raw_value, current_time)
                elif field_type == 'date':
                    normalized[field_name] = self._normalize_date(raw_value, current_time)
                elif field_type == 'time':
                    normalized[field_name] = self._normalize_time(raw_value, current_time)
                elif field_type == 'email':
                    normalized[field_name] = self._normalize_email(raw_value)
                elif field_type == 'phone':
                    normalized[field_name] = self._normalize_phone(raw_value)
                elif field_type in ['priority', 'status']:
                    normalized[field_name] = self._normalize_enum(raw_value)
                else:
                    # Default: clean string
                    normalized[field_name] = self._normalize_string(raw_value)
                
                logger.info(f"✅ Normalized '{field_name}': '{raw_value}' → '{normalized[field_name]}'")
                
            except Exception as e:
                logger.error(f"❌ Error normalizing '{field_name}': {str(e)}")
                # Keep original value on error
                normalized[field_name] = raw_value
        
        return normalized
    
    def _normalize_datetime(self, value: str, current_time: datetime) -> str:
        """
        Convert date+time to ISO format with timezone
        
        Examples:
            "tomorrow at 2 PM" → "2025-12-18T14:00:00+05:30"
            "next Monday at 3pm" → "2025-12-23T15:00:00+05:30"
        """
        # For now, combine date and time normalization
        value_lower = str(value).strip().lower()
        
        # Try to extract date and time separately
        date_part = self._normalize_date(value, current_time)
        time_part = self._normalize_time(value, current_time)
        
        # Combine into ISO datetime
        try:
            # Get timezone offset
            import time as time_module
            offset_seconds = -time_module.timezone if not time_module.daylight else -time_module.altzone
            offset_hours = offset_seconds // 3600
            offset_minutes = (offset_seconds % 3600) // 60
            tz_str = f"{offset_hours:+03d}:{offset_minutes:02d}"
            
            return f"{date_part}T{time_part}:00{tz_str}"
        except:
            return value
    
    def _normalize_date(self, value: str, current_time: datetime) -> str:
        """
        Convert relative dates to ISO format (YYYY-MM-DD)
        
        Examples:
            "tomorrow" → "2025-12-17"
            "next monday" → "2025-12-23"
            "12/20/2025" → "2025-12-20"
        """
        value = str(value).strip().lower()
        
        # Handle common relative dates
        if value in ['today', 'now']:
            return current_time.strftime('%Y-%m-%d')
        
        elif value == 'tomorrow':
            return (current_time + timedelta(days=1)).strftime('%Y-%m-%d')
        
        elif value == 'yesterday':
            return (current_time - timedelta(days=1)).strftime('%Y-%m-%d')
        
        elif 'next week' in value:
            return (current_time + timedelta(weeks=1)).strftime('%Y-%m-%d')
        
        elif 'next month' in value:
            # Approximate next month
            return (current_time + timedelta(days=30)).strftime('%Y-%m-%d')
        
        # Use AI to parse complex dates
        elif self.openai_client:
            return self._ai_parse_date(value, current_time)
        
        # Fallback: return as-is
        else:
            return value
    
    def _normalize_time(self, value: str, current_time: datetime) -> str:
        """
        Convert time to 24-hour format (HH:MM)
        
        Examples:
            "2 PM" → "14:00"
            "5:30pm" → "17:30"
            "morning" → "09:00"
        """
        value = str(value).strip().lower()
        
        # Handle common time expressions
        time_mappings = {
            'morning': '09:00',
            'noon': '12:00',
            'afternoon': '14:00',
            'evening': '18:00',
            'night': '20:00',
            'midnight': '00:00'
        }
        
        if value in time_mappings:
            return time_mappings[value]
        
        # Parse "2 PM", "5:30pm", etc.
        time_pattern = r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?'
        match = re.search(time_pattern, value, re.IGNORECASE)
        
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2)) if match.group(2) else 0
            meridiem = match.group(3).lower() if match.group(3) else None
            
            # Convert to 24-hour format
            if meridiem == 'pm' and hour != 12:
                hour += 12
            elif meridiem == 'am' and hour == 12:
                hour = 0
            
            return f"{hour:02d}:{minute:02d}"
        
        # Use AI for complex time parsing
        elif self.openai_client:
            return self._ai_parse_time(value, current_time)
        
        # Fallback
        return value
    
    def _normalize_email(self, value: str) -> str:
        """Clean and validate email address"""
        value = str(value).strip().lower()
        # Basic email validation
        if '@' in value and '.' in value:
            return value
        return value
    
    def _normalize_phone(self, value: str) -> str:
        """Clean phone number (remove spaces, dashes)"""
        value = str(value).strip()
        # Remove common separators
        value = value.replace(' ', '').replace('-', '').replace('(', '').replace(')', '')
        return value
    
    def _normalize_enum(self, value: str) -> str:
        """Normalize enum values (lowercase, clean)"""
        value = str(value).strip().lower()
        
        # Map common variations
        priority_map = {
            'high': 'high',
            'urgent': 'high',
            'critical': 'high',
            'medium': 'medium',
            'normal': 'medium',
            'low': 'low'
        }
        
        return priority_map.get(value, value)
    
    def _normalize_string(self, value: str) -> str:
        """Clean generic string values"""
        value = str(value).strip()
        # Capitalize first letter
        if value:
            value = value[0].upper() + value[1:]
        return value
    
    def _ai_parse_date(self, value: str, current_time: datetime) -> str:
        """
        Use OpenAI to parse complex date expressions
        
        Examples:
            "next monday" → "2025-12-23"
            "in 3 days" → "2025-12-19"
        """
        try:
            prompt = f"""Convert this date expression to ISO format (YYYY-MM-DD).

Current date: {current_time.strftime('%Y-%m-%d')} ({current_time.strftime('%A')})
Date expression: "{value}"

Return ONLY the ISO date (YYYY-MM-DD), nothing else.

Examples:
- "next monday" when today is Tuesday Dec 16, 2025 → 2025-12-22
- "in 3 days" when today is Dec 16, 2025 → 2025-12-19
- "december 25" when today is Dec 16, 2025 → 2025-12-25
"""
            
            response = self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a date parser. Return only ISO dates."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=20,
                temperature=0
            )
            
            parsed_date = response.choices[0].message.content.strip()
            
            # Validate format
            if re.match(r'\d{4}-\d{2}-\d{2}', parsed_date):
                return parsed_date
            else:
                return value
                
        except Exception as e:
            logger.error(f"❌ AI date parsing failed: {str(e)}")
            return value
    
    def _ai_parse_time(self, value: str, current_time: datetime) -> str:
        """
        Use OpenAI to parse complex time expressions
        
        Examples:
            "half past two" → "14:30"
            "quarter to five" → "16:45"
        """
        try:
            prompt = f"""Convert this time expression to 24-hour format (HH:MM).

Time expression: "{value}"

Return ONLY the time in HH:MM format, nothing else.

Examples:
- "half past two pm" → 14:30
- "quarter to five" → 16:45
- "8 in the evening" → 20:00
"""
            
            response = self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a time parser. Return only HH:MM format."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=10,
                temperature=0
            )
            
            parsed_time = response.choices[0].message.content.strip()
            
            # Validate format
            if re.match(r'\d{2}:\d{2}', parsed_time):
                return parsed_time
            else:
                return value
                
        except Exception as e:
            logger.error(f"❌ AI time parsing failed: {str(e)}")
            return value


# Global instance
slot_normalizer = SlotNormalizer()


# Convenience function
def normalize_slots(slots: Dict[str, Any], field_definitions: List[Dict[str, Any]], current_time: Optional[datetime] = None) -> Dict[str, Any]:
    """Normalize slot values to standardized formats using field definitions"""
    return slot_normalizer.normalize_slots(slots, field_definitions, current_time)
