"""
AWS Polly Service Module
Handles text-to-speech conversion using AWS Polly
"""

import boto3
from botocore.exceptions import ClientError
import io
import os

# Initialize Polly client with region from environment
AWS_REGION = os.getenv('AWS_DEFAULT_REGION', 'ap-south-1')
polly_client = boto3.client('polly', region_name=AWS_REGION)


def text_to_speech(text, voice_id='Joanna', output_format='mp3'):
    """
    Convert text to speech using AWS Polly service
    
    Args:
        text (str): Text to convert to speech
        voice_id (str): Voice ID to use (default: 'Joanna')
        output_format (str): Output format (default: 'mp3')
        
    Returns:
        dict: Contains 'success' (bool) and 'audio' (bytes) or 'error' (str)
    """
    try:
        # Validate input
        if not text or len(text.strip()) == 0:
            return {'success': False, 'error': 'Text cannot be empty'}
        
        if len(text) > 3000:
            return {'success': False, 'error': 'Text exceeds maximum length of 3000 characters'}
        
        # Call Polly API
        response = polly_client.synthesize_speech(
            Text=text,
            OutputFormat=output_format,
            VoiceId=voice_id,
            Engine='neural'  # Use neural engine for better quality
        )
        
        # Read audio stream
        audio_stream = response['AudioStream'].read()
        
        return {
            'success': True,
            'audio': audio_stream,
            'content_type': 'audio/mpeg'
        }
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        error_message = e.response['Error']['Message']
        return {'success': False, 'error': f'{error_code}: {error_message}'}
    
    except Exception as e:
        return {'success': False, 'error': f'Unexpected error: {str(e)}'}


def get_available_voices():
    """
    Get list of available voices from AWS Polly
    
    Returns:
        dict: Contains 'success' (bool) and 'voices' (list) or 'error' (str)
    """
    try:
        response = polly_client.describe_voices()
        
        voices = [
            {
                'id': voice['Id'],
                'name': voice['Name'],
                'language': voice['LanguageName']
            }
            for voice in response['Voices']
        ]
        
        return {'success': True, 'voices': voices}
        
    except ClientError as e:
        return {'success': False, 'error': f'Error fetching voices: {str(e)}'}
