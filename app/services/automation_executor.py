"""
Automation Executor Module - Event-Driven Architecture
Executes N8N automation unconditionally when intent event is received
"""

import os
import logging
import requests
from typing import Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class AutomationExecutor:
    """
    Executes N8N automation unconditionally
    
    No routing logic, no conditional checks.
    If called, automation MUST execute.
    """
    
    def __init__(self):
        self.n8n_enabled = os.getenv('N8N_PREPROCESSING_ENABLED', 'false').lower() == 'true'
        self.n8n_url = os.getenv('N8N_PREPROCESSING_URL')
        self.timeout = int(os.getenv('N8N_PREPROCESSING_TIMEOUT', '10'))
        
        if self.n8n_enabled and not self.n8n_url:
            logger.warning("⚠️ N8N enabled but N8N_PREPROCESSING_URL not configured")
            self.n8n_enabled = False
    
    def handle_intent_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes automation unconditionally
        
        Args:
            event: Intent event dictionary containing:
                - type: 'intent_detected'
                - intent: Intent type (e.g., 'booking')
                - message: Original user message
                - confidence: Classification confidence
                - timestamp: Event timestamp
                - context: Additional context (session_id, agent_id, etc.)
                
        Returns:
            Automation result dictionary:
            {
                'success': True/False,
                'result': {...},  # N8N response data
                'execution_time': 0.5,
                'error': None
            }
        """
        try:
            logger.info(f"🚀 Executing automation for intent: {event.get('intent')}")
            logger.info(f"📦 Intent event: {event}")
            
            # Check if N8N is enabled
            if not self.n8n_enabled:
                logger.warning("⚠️ N8N disabled, returning fallback")
                return self._create_fallback_result("N8N automation disabled")
            
            # Execute N8N webhook
            start_time = datetime.utcnow()
            
            # Prepare payload for N8N
            payload = {
                'event_type': event.get('type'),
                'intent': event.get('intent'),
                'message': event.get('message'),
                'confidence': event.get('confidence'),
                'collected_slots': event.get('collected_slots', {}),  # Include collected slots
                'timestamp': event.get('timestamp'),
                'session_id': event.get('context', {}).get('session_id'),
                'agent_id': event.get('context', {}).get('agent_id'),
                'user_id': event.get('context', {}).get('user_id'),
            }
            
            logger.info(f"📤 Calling N8N webhook: {self.n8n_url}")
            logger.info(f"📨 Payload: {payload}")
            
            # Execute HTTP request
            response = requests.post(
                self.n8n_url,
                json=payload,
                timeout=self.timeout,
                headers={'Content-Type': 'application/json'}
            )
            
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            
            # Handle response
            if response.status_code == 200:
                result_data = response.json()
                
                logger.info(f"✅ N8N automation successful (took {execution_time:.2f}s)")
                logger.info(f"📥 N8N response: {result_data}")
 
                return {
                    'success': True,
                    'result': result_data,
                    'execution_time': execution_time,
                    'error': None
                }
            else:
                logger.warning(f"⚠️ N8N returned status {response.status_code}")
                return self._create_fallback_result(
                    f"N8N returned status {response.status_code}",
                    execution_time=execution_time
                )
                
        except requests.Timeout:
            logger.error(f"⏱️ N8N automation timeout after {self.timeout}s")
            return self._create_fallback_result("N8N timeout")
            
        except Exception as e:
            logger.error(f"❌ Automation execution error: {str(e)}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return self._create_fallback_result(str(e))
    
    def _create_fallback_result(self, error_message: str, execution_time: float = 0.0) -> Dict[str, Any]:
        """
        Create fallback result when automation fails
        
        Args:
            error_message: Error description
            execution_time: Time taken before failure
            
        Returns:
            Fallback result dictionary
        """
        return {
            'success': False,
            'result': {
                'fallback': True,
                'message': 'Automation unavailable, proceeding with standard response'
            },
            'execution_time': execution_time,
            'error': error_message
        }


# Global instance
automation_executor = AutomationExecutor()


# Convenience function
def execute_automation(event: Dict[str, Any]) -> Dict[str, Any]:
    """Execute automation for intent event"""
    return automation_executor.handle_intent_event(event)
