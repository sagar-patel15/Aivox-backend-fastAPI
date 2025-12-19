"""
Transcribe and TTS Routes
Handles audio transcription and text-to-speech conversion
"""

from fastapi import APIRouter, File, UploadFile, HTTPException, status
from fastapi.responses import StreamingResponse
from app.services.transcribe_service import transcribe_audio
from app.services.polly_service import text_to_speech, get_available_voices
from app.models.common import ErrorResponse
from pydantic import BaseModel
from typing import Optional
import logging
import os
import io

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Speech"])


class TTSRequest(BaseModel):
    """Text-to-speech request"""
    text: str
    voice_id: Optional[str] = "Joanna"
    engine: Optional[str] = "neural"


def allowed_file(filename: str) -> bool:
    """Check if file has allowed extension"""
    if not filename:
        return False
    allowed_extensions = {'wav', 'mp3', 'm4a', 'flac', 'ogg', 'webm'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_extensions


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    """
    Transcribe audio file to text using AWS Transcribe
    
    Args:
        file: Audio file (wav, mp3, m4a, flac, ogg, webm)
        
    Returns:
        JSON with transcribed text
    """
    try:
        logger.info(f"📁 Received file: {file.filename}")
        
        # Validate file
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='No file provided'
            )
        
        if not allowed_file(file.filename):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Invalid file type. Allowed: wav, mp3, m4a, flac, ogg, webm'
            )
        
        # Read file content
        file_content = await file.read()
        file_size = len(file_content)
        
        logger.info(f"📊 File size: {file_size} bytes")
        
        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Empty file'
            )
        
        if file_size > 100 * 1024 * 1024:  # 100MB limit
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail='File too large. Maximum size: 100MB'
            )
        
        # Save temporarily
        upload_folder = os.getenv('UPLOAD_FOLDER', 'uploads')
        os.makedirs(upload_folder, exist_ok=True)
        
        # Save file
        filepath = os.path.join(upload_folder, file.filename)
        with open(filepath, 'wb') as f:
            f.write(file_content)
        
        logger.info(f"💾 File saved: {filepath}")
        
        # Transcribe
        result = transcribe_audio(filepath)
        
        # Clean up
        try:
            os.remove(filepath)
            logger.info(f"🗑️  File deleted: {filepath}")
        except:
            pass
        
        if result['success']:
            return {
                'success': True,
                'text': result['text'],
                'confidence': result.get('confidence'),
                'duration': result.get('duration')
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.get('error', 'Transcription failed')
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Transcription error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("/tts")
async def text_to_speech_endpoint(request: TTSRequest):
    """
    Convert text to speech using AWS Polly
    
    Args:
        request: TTS request with text and voice options
        
    Returns:
        MP3 audio file
    """
    try:
        if not request.text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Text is required'
            )
        
        logger.info(f"🔊 Generating speech for: {request.text[:50]}...")
        
        # Call text_to_speech function
        result = text_to_speech(
            text=request.text,
            voice_id=request.voice_id,
            output_format='mp3'
        )
        
        if not result.get('success'):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.get('error', 'Speech synthesis failed')
            )
        
        audio_content = result.get('audio')
        
        if not audio_content:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail='Speech synthesis failed - no audio returned'
            )
        
        logger.info(f"✅ Speech generated: {len(audio_content)} bytes")
        
        # Return audio as streaming response
        return StreamingResponse(
            io.BytesIO(audio_content),
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": "attachment; filename=speech.mp3"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ TTS error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/voices")
async def get_voices_endpoint():
    """
    Get list of available AWS Polly voices
    
    Returns:
        JSON with list of voices
    """
    try:
        result = get_available_voices()
        
        if result.get('success'):
            return {
                'success': True,
                'voices': result.get('voices', []),
                'count': len(result.get('voices', []))
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.get('error', 'Failed to retrieve voices')
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error retrieving voices: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
