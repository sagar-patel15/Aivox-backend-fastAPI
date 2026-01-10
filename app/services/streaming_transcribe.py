"""
AWS Transcribe Streaming Service - TRUE STREAMING IMPLEMENTATION
Uses amazon-transcribe SDK for real-time HTTP/2 streaming
"""

import asyncio
import json
import base64
import os
import logging
from amazon_transcribe.client import TranscribeStreamingClient as AWSStreamingClient
from amazon_transcribe.handlers import TranscriptResultStreamHandler
from amazon_transcribe.model import TranscriptEvent

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Enable debug logging

class MyEventHandler(TranscriptResultStreamHandler):
    """
    Handler for processing transcription events from AWS
    """
    def __init__(self, transcript_result_stream, result_queue):
        super().__init__(transcript_result_stream)
        self.result_queue = result_queue
        logger.debug("🎧 EventHandler initialized")

    async def handle_transcript_event(self, transcript_event: TranscriptEvent):
        """
        Process a single transcript event
        """
        logger.debug(f"📨 Received transcript event: {transcript_event}")
        results = transcript_event.transcript.results
        logger.debug(f"📊 Number of results: {len(results)}")
        
        for result in results:
            if not result.alternatives:
                logger.debug("⚠️ No alternatives in result")
                continue
                
            alternative = result.alternatives[0]
            transcript = alternative.transcript
            confidence = alternative.confidence if hasattr(alternative, 'confidence') else 0.0
            
            logger.info(f"📝 Transcript: '{transcript}' (is_partial={result.is_partial})")
            
            # Filter low confidence results to prevent noise (like "I" with 0.0 confidence)
            if not result.is_partial:
                # Relaxed filtering: Only block VERY short utterances with low confidence
                # This prevents blocking valid speech that might have lower confidence
                if len(transcript.strip()) < 2 and confidence < 0.5:
                    logger.info(f"🔇 Ignoring short low-confidence transcript: '{transcript}' (confidence={confidence})")
                    continue
            
            # Put result in queue for main loop to consume
            await self.result_queue.put({
                'type': 'transcript',
                'text': transcript,
                'is_partial': result.is_partial,
                'confidence': confidence
            })
            logger.debug(f"✅ Added transcript to queue")

class TranscribeStreamingClient:
    """
    Wrapper for AWS Transcribe Streaming Client
    """
    def __init__(self, language_code='en-US', media_encoding='pcm', sample_rate=44100):
        self.language_code = language_code
        self.media_encoding = media_encoding
        self.sample_rate = sample_rate
        self.client = AWSStreamingClient(region=os.getenv('AWS_REGION', 'us-east-1'))
        self.stream = None
        self.handler = None
        self.audio_queue = asyncio.Queue()
        self.result_queue = asyncio.Queue()
        self.is_running = False
        self._task = None

    async def connect(self):
        """
        Start the transcription stream
        """
        try:
            logger.info(f"Connecting to AWS Transcribe Streaming ({self.language_code})...")
            self.stream = await self.client.start_stream_transcription(
                language_code=self.language_code,
                media_sample_rate_hz=self.sample_rate,
                media_encoding=self.media_encoding
            )
            
            self.handler = MyEventHandler(self.stream.output_stream, self.result_queue)
            self.is_running = True
            
            # Start processing loops in background - DON'T AWAIT
            self._task = asyncio.create_task(self._process_stream())
            logger.info("✅ Connected to AWS Transcribe Streaming")
            logger.info("✅ Background processing task started")
            
        except Exception as e:
            logger.error(f"❌ Connection failed: {str(e)}", exc_info=True)
            raise

    async def _process_stream(self):
        """
        Internal loop to handle input (audio) and output (events)
        """
        logger.info("🚀 Starting stream processing loops...")
        
        # Start handler loop
        handler_task = asyncio.create_task(self.handler.handle_events())
        logger.debug("✅ Handler task created")
        
        # Start audio sender loop
        sender_task = asyncio.create_task(self._send_audio_loop())
        logger.debug("✅ Sender task created")
        
        try:
            # Wait for either task to finish (or error)
            done, pending = await asyncio.wait(
                [handler_task, sender_task], 
                return_when=asyncio.FIRST_COMPLETED
            )
            
            # If one finished/failed, cancel the other
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                    
        except asyncio.CancelledError:
            logger.info("🛑 Stream processing cancelled")
            handler_task.cancel()
            sender_task.cancel()
            await asyncio.gather(handler_task, sender_task, return_exceptions=True)
            
        except Exception as e:
            logger.error(f"❌ Stream processing error: {str(e)}", exc_info=True)
            handler_task.cancel()
            sender_task.cancel()
            
        finally:
            self.is_running = False
            logger.info("🏁 Stream processing ended")

    async def _send_audio_loop(self):
        """
        Continuously send audio chunks from queue to AWS
        """
        try:
            logger.debug("🎵 Audio sender loop started")
            chunk_count = 0
            while self.is_running:
                chunk = await self.audio_queue.get()
                if chunk is None:  # End of stream signal
                    logger.info("🛑 Received end-of-stream signal")
                    break
                
                chunk_count += 1
                # logger.debug(f"📤 Sending audio chunk #{chunk_count} ({len(chunk)} bytes)")
                await self.stream.input_stream.send_audio_event(audio_chunk=chunk)
                # logger.debug(f"✅ Chunk #{chunk_count} sent successfully")
                
            logger.info(f"🏁 Audio sender loop ending. Total chunks sent: {chunk_count}")
            await self.stream.input_stream.end_stream()
            logger.info("✅ Stream ended")
            
        except asyncio.CancelledError:
            logger.info("🛑 Audio sender loop cancelled")
            raise
        except Exception as e:
            logger.error(f"❌ Error sending audio: {str(e)}", exc_info=True)

    async def send_audio_chunk(self, audio_chunk):
        """
        Add audio chunk to the processing queue
        """
        if not self.is_running:
            # If we are closing, just ignore new chunks instead of raising error
            return
        
        # logger.debug(f"📥 Queuing audio chunk ({len(audio_chunk)} bytes)")
        await self.audio_queue.put(audio_chunk)
        # logger.debug(f"✅ Audio chunk queued. Queue size: {self.audio_queue.qsize()}")

    async def send_end_stream(self):
        """
        Signal end of audio stream
        """
        if self.is_running:
            await self.audio_queue.put(None)

    async def receive_transcripts(self):
        """
        Yield transcripts from the result queue
        """
        logger.debug("👂 Starting to listen for transcripts...")
        transcript_count = 0
        
        while self.is_running or not self.result_queue.empty():
            try:
                # Wait for result with timeout to allow checking is_running
                result = await asyncio.wait_for(self.result_queue.get(), timeout=0.1)
                transcript_count += 1
                logger.info(f"📬 Received transcript #{transcript_count}: {result}")
                yield result
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"❌ Error receiving transcript: {str(e)}", exc_info=True)
                break
        
        logger.info(f"🏁 Transcript receiver ending. Total transcripts: {transcript_count}")

    async def close(self):
        """
        Clean up resources gracefully
        """
        logger.info("🔒 Closing TranscribeStreamingClient...")
        self.is_running = False
        
        # Unblock audio queue if stuck
        try:
            self.audio_queue.put_nowait(None)
        except:
            pass
            
        if self._task:
            # Give it a moment to finish gracefully
            try:
                await asyncio.wait_for(asyncio.shield(self._task), timeout=2.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                logger.warning("⚠️ Forcing task cancellation...")
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            except Exception as e:
                logger.error(f"❌ Error during close: {str(e)}")
        
        logger.info("✅ TranscribeStreamingClient closed")