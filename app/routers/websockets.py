"""
WebSocket Routes
Handles real-time audio streaming and transcription
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from app.services.streaming_transcribe import TranscribeStreamingClient
from app.services.chatbot_service import chatbot_service, get_chatbot_response
import logging
import asyncio
import json
import base64
import time

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSockets"])

@router.websocket("/ws/stream-transcribe")
@router.websocket("/stream-transcribe")
async def stream_transcribe(websocket: WebSocket):
    """
    WebSocket endpoint for real-time transcription streaming
    Matches Flask implementation
    """
    await websocket.accept()
    logger.info("🔌 WebSocket connection established (stream-transcribe)")
    
    client = None
    session_id = f"session_{int(time.time())}"
    agent_id = None
    mode = 's2s'
    
    # Task to listen for transcripts
    transcript_task = None
    
    try:
        while True:
            # Receive message from client
            message = await websocket.receive_text()
            
            try:
                data = json.loads(message)
                msg_type = data.get('type')
                
                if msg_type == 'ping':
                    await websocket.send_json({'type': 'pong'})
                
                elif msg_type == 'start':
                    logger.info("🎤 Starting real-time transcription")
                    
                    agent_id = data.get('agent_id')
                    mode = data.get('mode', 's2s')
                    
                    if agent_id:
                        logger.info(f"🤖 Using agent: {agent_id}")
                    logger.info(f"📋 Mode: {mode}")
                    
                    # Create streaming client
                    client = TranscribeStreamingClient(
                        language_code=data.get('language_code', 'en-US'),
                        media_encoding=data.get('media_encoding', 'pcm'),
                        sample_rate=data.get('sample_rate', 44100)
                    )
                    
                    # Connect to AWS Transcribe
                    await client.connect()
                    logger.info("✅ Transcription session started")
                    
                    # Start background task to listen for transcripts
                    async def transcript_listener():
                        logger.info("👂 Starting transcript listener...")
                        try:
                            async for transcript in client.receive_transcripts():
                                logger.debug(f"📬 Got transcript: {transcript}")
                                
                                if transcript.get('type') == 'transcript':
                                    transcript_text = transcript.get('text', '')
                                    is_partial = transcript.get('is_partial', False)
                                    
                                    # Always send transcript to frontend
                                    await websocket.send_json({
                                        'type': 'transcript',
                                        'text': transcript_text,
                                        'is_partial': is_partial,
                                        'confidence': transcript.get('confidence', 0)
                                    })
                                    
                                    # If final transcript and mode requires AI response
                                    if not is_partial and mode in ['s2s', 't2s']:
                                        logger.info(f"🤖 Getting AI response for: {transcript_text[:50]}...")
                                        
                                        # Send thinking indicator
                                        await websocket.send_json({
                                            'type': 'thinking',
                                            'message': 'Thinking...'
                                        })
                                        
                                        try:
                                            # Get AI response
                                            user_id = session_id
                                            response = await get_chatbot_response(
                                                transcript_text,
                                                voice_id='Joanna',
                                                agent_id=agent_id,
                                                user_id=user_id
                                            )
                                            
                                            if response.get('success'):
                                                # Send response text
                                                await websocket.send_json({
                                                    'type': 'response_text',
                                                    'text': response['response_text'],
                                                    'agent_id': agent_id
                                                })
                                                
                                                # Send audio chunks if s2s
                                                if mode == 's2s':
                                                    audio_base64 = response.get('audio_stream', '')
                                                    if audio_base64:
                                                        chunk_size = 50000
                                                        for i in range(0, len(audio_base64), chunk_size):
                                                            chunk = audio_base64[i:i+chunk_size]
                                                            is_final = (i + chunk_size) >= len(audio_base64)
                                                            
                                                            await websocket.send_json({
                                                                'type': 'audio_chunk',
                                                                'chunk': chunk,
                                                                'is_final': is_final
                                                            })
                                                
                                                # Send speech marks
                                                speech_marks = response.get('speech_marks')
                                                if speech_marks:
                                                    await websocket.send_json({
                                                        'type': 'speech_marks',
                                                        'marks': speech_marks
                                                    })
                                                
                                                # Send completion
                                                await websocket.send_json({
                                                    'type': 'response_complete',
                                                    'message': 'Response complete'
                                                })
                                                
                                            else:
                                                await websocket.send_json({
                                                    'type': 'error',
                                                    'message': response.get('error', 'Failed to get response')
                                                })
                                                
                                        except Exception as ai_error:
                                            logger.error(f"❌ Error getting AI response: {str(ai_error)}")
                                            await websocket.send_json({
                                                'type': 'error',
                                                'message': f'AI error: {str(ai_error)}'
                                            })
                                            
                        except Exception as e:
                            logger.error(f"❌ Error in transcript listener: {str(e)}")
                    
                    transcript_task = asyncio.create_task(transcript_listener())
                    
                    # Send confirmation
                    await websocket.send_json({
                        'type': 'started',
                        'message': 'Transcription started'
                    })
                
                elif msg_type == 'audio' and client:
                    audio_data = data.get('audio')
                    if audio_data:
                        try:
                            audio_bytes = base64.b64decode(audio_data)
                            await client.send_audio_chunk(audio_bytes)
                        except Exception as e:
                            logger.error(f"❌ Error buffering audio: {str(e)}")
                
                elif msg_type == 'stop':
                    logger.info("⏹️ Stopping transcription")
                    if client:
                        await client.send_end_stream()
                        # Allow time for final transcripts
                        await asyncio.sleep(1)
                        await client.close()
                        
                        if transcript_task:
                            transcript_task.cancel()
                            try:
                                await transcript_task
                            except asyncio.CancelledError:
                                pass
                        
                        await websocket.send_json({
                            'type': 'stopped',
                            'message': 'Transcription stopped'
                        })
                        client = None
                
                elif msg_type == 'text_message':
                    logger.info(f"💬 Text message received: {data.get('text', '')[:50]}...")
                    text_input = data.get('text', '').strip()
                    voice_id = data.get('voice_id', 'Joanna')
                    
                    if not text_input:
                        await websocket.send_json({'type': 'error', 'message': 'Text cannot be empty'})
                    else:
                        await websocket.send_json({'type': 'thinking', 'message': 'Bot is thinking...'})
                        
                        response = await get_chatbot_response(
                            text_input,
                            voice_id=voice_id,
                            session_id=session_id,
                            agent_id=agent_id,
                            user_id=session_id
                        )
                        
                        if response.get('success'):
                            await websocket.send_json({
                                'type': 'response_text',
                                'text': response.get('response_text', ''),
                                'agent_id': agent_id
                            })
                            
                            if mode == 's2s':
                                audio_base64 = response.get('audio_stream', '')
                                if audio_base64:
                                    chunk_size = 8192
                                    for i in range(0, len(audio_base64), chunk_size):
                                        chunk = audio_base64[i:i+chunk_size]
                                        await websocket.send_json({
                                            'type': 'audio_chunk',
                                            'chunk': chunk,
                                            'is_final': (i + chunk_size) >= len(audio_base64)
                                        })
                            
                            await websocket.send_json({
                                'type': 'response_complete',
                                'session_id': session_id
                            })
                        else:
                            await websocket.send_json({'type': 'error', 'message': response.get('error')})
                            
            except json.JSONDecodeError:
                pass
            except Exception as e:
                logger.error(f"❌ Error processing message: {str(e)}")
                
    except WebSocketDisconnect:
        logger.info("❌ WebSocket disconnected")
    except Exception as e:
        logger.error(f"❌ WebSocket error: {str(e)}")
    finally:
        if client:
            await client.close()
        if transcript_task:
            transcript_task.cancel()


@router.websocket("/ws/chatbot-stream")
@router.websocket("/chatbot-stream")
async def chatbot_stream(websocket: WebSocket):
    """
    WebSocket endpoint for real-time chatbot
    Matches Flask implementation
    """
    await websocket.accept()
    logger.info("🤖 Chatbot WebSocket connection established")
    
    client = None
    session_id = f"session_{int(time.time())}"
    transcript_task = None
    
    try:
        while True:
            message = await websocket.receive_text()
            
            try:
                data = json.loads(message)
                msg_type = data.get('type')
                
                if msg_type == 'ping':
                    await websocket.send_json({'type': 'pong'})
                    
                elif msg_type == 'system_prompt':
                    prompt_text = data.get('prompt', '').strip()
                    if prompt_text:
                        chatbot_service.set_system_prompt(session_id, prompt_text)
                        await websocket.send_json({
                            'type': 'system_prompt_updated',
                            'message': 'System prompt updated successfully'
                        })
                
                elif msg_type == 'start':
                    logger.info(f"🎤 Starting chatbot session: {session_id}")
                    agent_id = data.get('agent_id')
                    
                    client = TranscribeStreamingClient(
                        language_code=data.get('language_code', 'en-US'),
                        media_encoding=data.get('media_encoding', 'pcm'),
                        sample_rate=data.get('sample_rate', 44100)
                    )
                    
                    await client.connect()
                    
                    await websocket.send_json({
                        'type': 'chatbot_started',
                        'session_id': session_id,
                        'message': 'Chatbot session started'
                    })
                    
                    # Start listener
                    async def transcript_listener():
                        try:
                            async for transcript in client.receive_transcripts():
                                if transcript.get('type') == 'transcript':
                                    text = transcript.get('text', '')
                                    is_partial = transcript.get('is_partial', False)
                                    
                                    await websocket.send_json({
                                        'type': 'transcript',
                                        'text': text,
                                        'is_partial': is_partial
                                    })
                                    
                                    if not is_partial:
                                        await websocket.send_json({'type': 'thinking', 'message': 'Thinking...'})
                                        
                                        response = await get_chatbot_response(
                                            text,
                                            voice_id=data.get('voice_id', 'Joanna'),
                                            session_id=session_id,
                                            agent_id=agent_id,
                                            user_id=session_id
                                        )
                                        
                                        if response.get('success'):
                                            await websocket.send_json({
                                                'type': 'response_text',
                                                'text': response['response_text']
                                            })
                                            
                                            audio = response.get('audio_stream')
                                            if audio:
                                                chunk_size = 50000
                                                for i in range(0, len(audio), chunk_size):
                                                    chunk = audio[i:i+chunk_size]
                                                    await websocket.send_json({
                                                        'type': 'audio_chunk',
                                                        'chunk': chunk,
                                                        'is_final': (i+chunk_size)>=len(audio)
                                                    })
                                            
                                            marks = response.get('speech_marks')
                                            if marks:
                                                await websocket.send_json({
                                                    'type': 'speech_marks',
                                                    'marks': marks
                                                })
                                                
                                            await websocket.send_json({'type': 'response_complete'})
                                        else:
                                            await websocket.send_json({'type': 'error', 'message': response.get('error')})
                                            
                        except Exception as e:
                            logger.error(f"Listener error: {e}")

                    transcript_task = asyncio.create_task(transcript_listener())
                
                elif msg_type == 'audio' and client:
                    audio_data = data.get('audio')
                    if audio_data:
                        try:
                            await client.send_audio_chunk(base64.b64decode(audio_data))
                        except Exception as e:
                            logger.error(f"Audio error: {e}")
                            
                elif msg_type == 'stop':
                    if client:
                        await client.send_end_stream()
                        await asyncio.sleep(1)
                        await client.close()
                        if transcript_task:
                            transcript_task.cancel()
                        client = None
                        await websocket.send_json({'type': 'stopped'})
                        
            except json.JSONDecodeError:
                pass
            except Exception as e:
                logger.error(f"Message error: {e}")
                
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        if client:
            await client.close()
        if transcript_task:
            transcript_task.cancel()
