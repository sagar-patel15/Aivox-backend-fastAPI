"""
AWS Transcribe Service Module
Handles audio file transcription using AWS Transcribe
"""

import boto3
import os
import time
from botocore.exceptions import ClientError
from urllib.parse import urlparse
import requests

# Initialize clients with region from environment
AWS_REGION = os.getenv('AWS_DEFAULT_REGION', 'ap-south-1')
transcribe_client = boto3.client('transcribe', region_name=AWS_REGION)
s3_client = boto3.client('s3', region_name=AWS_REGION)


from typing import Dict, Any, Union

def transcribe_audio(file_path: str) -> Dict[str, Any]:
    """
    Transcribe an audio file using AWS Transcribe service
    
    Args:
        file_path (str): Path to the audio file
        
    Returns:
        Dict[str, Any]: Contains 'success' (bool) and 'text' or 'error' (str)
    """
    try:
        # Validate file exists
        if not os.path.exists(file_path):
            print(f"❌ File not found: {file_path}")
            return {'success': False, 'error': 'File not found'}
        
        print(f"\n🎤 Starting transcription for: {file_path}")
        
        # Generate unique job name and S3 key
        job_name = f"transcribe-job-{int(time.time())}"
        s3_bucket = os.getenv('S3_BUCKET_NAME', 'aws-transcribe-polly-demo')
        s3_key = f"uploads/{os.path.basename(file_path)}"
        
        print(f"📝 Job name: {job_name}")
        print(f"🪣 S3 bucket: {s3_bucket}")
        print(f"📂 S3 key: {s3_key}")
        
        # Create S3 bucket if it doesn't exist
        try:
            s3_client.head_bucket(Bucket=s3_bucket)
            print(f"✅ S3 bucket exists: {s3_bucket}")
        except ClientError:
            # Bucket doesn't exist, create it
            print(f"📦 Creating S3 bucket: {s3_bucket}")
            s3_client.create_bucket(Bucket=s3_bucket)
            print(f"✅ S3 bucket created: {s3_bucket}")
        
        # Upload file to S3
        print(f"📤 Uploading file to S3...")
        s3_client.upload_file(file_path, s3_bucket, s3_key)
        print(f"✅ File uploaded to S3: s3://{s3_bucket}/{s3_key}")
        
        # Create S3 URI for Transcribe
        file_uri = f"s3://{s3_bucket}/{s3_key}"
        
        # Determine media format from file extension
        file_ext = os.path.splitext(file_path)[1].lower().strip('.')
        media_format = file_ext if file_ext in ['mp3', 'wav', 'flac', 'ogg', 'm4a', 'webm'] else 'mp3'
        
        print(f"🎵 File extension: {file_ext}")
        print(f"🎵 Media format: {media_format}")
        
        # Start transcription job
        print(f"🚀 Starting AWS Transcribe job...")
        response = transcribe_client.start_transcription_job(
            TranscriptionJobName=job_name,
            Media={'MediaFileUri': file_uri},
            MediaFormat=media_format,
            LanguageCode='en-US'
        )
        print(f"✅ Transcribe job started: {job_name}")
        
        # Poll for job completion
        max_attempts = 120  # Increased timeout
        attempt = 0
        
        print(f"⏳ Polling for job completion (max {max_attempts * 2} seconds)...")
        
        while attempt < max_attempts:
            job = transcribe_client.get_transcription_job(TranscriptionJobName=job_name)
            status = job['TranscriptionJob']['TranscriptionJobStatus']
            
            print(f"  [{attempt + 1}/{max_attempts}] Status: {status}")
            
            if status == 'COMPLETED':
                print(f"✅ Transcription job completed!")
                
                # Extract transcript from the output
                transcript_uri = job['TranscriptionJob']['Transcript']['TranscriptFileUri']
                print(f"📄 Transcript URI: {transcript_uri}")
                
                # Download and parse the transcript JSON from S3
                transcript_text = None
                try:
                    print(f"\n📥 DOWNLOADING TRANSCRIPT FROM S3")
                    print(f"📄 Full transcript URI: {transcript_uri}")
                    print(f"📄 URI length: {len(transcript_uri)} characters")
                    
                    # AWS Transcribe returns a presigned HTTPS URL
                    # We can fetch directly from this URL without needing S3 credentials
                    print(f"\n🔍 Detecting URI type...")
                    
                    if transcript_uri.startswith('https://'):
                        print(f"✅ Presigned HTTPS URL detected")
                        print(f"🔽 Fetching transcript directly from presigned URL...")
                        
                        # Fetch the transcript JSON directly from the presigned URL
                        response = requests.get(transcript_uri, timeout=30)
                        response.raise_for_status()  # Raise exception for bad status codes
                        
                        print(f"✅ Downloaded successfully (status: {response.status_code})")
                        transcript_body = response.text
                        
                    elif transcript_uri.startswith('s3://'):
                        print(f"✅ S3 URI detected")
                        
                        # Parse the S3 URI to extract the object key
                        parsed = urlparse(transcript_uri)
                        transcript_key = parsed.path.lstrip('/')
                        
                        print(f"📂 Extracted key: {transcript_key}")
                        print(f"🔽 Fetching from S3 bucket: {s3_bucket}")
                        
                        # Fetch from S3
                        transcript_response = s3_client.get_object(Bucket=s3_bucket, Key=transcript_key)
                        transcript_body = transcript_response['Body'].read().decode('utf-8')
                        print(f"✅ Downloaded successfully")
                    else:
                        raise ValueError(f"Unknown URI type: {transcript_uri[:50]}...")
                    
                    # Parse the JSON
                    print(f"📊 Parsing JSON...")
                    import json
                    transcript_data = json.loads(transcript_body)
                    
                    print(f"📊 Transcript data structure: {list(transcript_data.keys())}")
                    
                    # Extract transcript text
                    if 'results' in transcript_data and 'transcripts' in transcript_data['results']:
                        if len(transcript_data['results']['transcripts']) > 0:
                            transcript_text = transcript_data['results']['transcripts'][0]['transcript']
                            print(f"✅ Extracted transcript text: {transcript_text[:100]}...")
                        else:
                            transcript_text = "No transcripts found in results"
                            print(f"⚠️ {transcript_text}")
                    else:
                        transcript_text = "Unexpected transcript data structure"
                        print(f"⚠️ {transcript_text}")
                    
                except Exception as e:
                    print(f"❌ Error parsing transcript: {str(e)}")
                    print(f"❌ Exception type: {type(e).__name__}")
                    import traceback
                    print(f"❌ Traceback:\n{traceback.format_exc()}")
                    transcript_text = f"Transcription completed but could not extract text: {str(e)}"
                
                print(f"✅ Returning transcribed text to frontend")
                return {
                    'success': True,
                    'text': transcript_text,
                    'job_name': job_name
                }
            
            elif status == 'FAILED':
                failure_reason = job['TranscriptionJob'].get('FailureReason', 'Unknown error')
                print(f"❌ Transcription failed: {failure_reason}")
                return {'success': False, 'error': f'Transcription failed: {failure_reason}'}
            
            # Wait before polling again
            time.sleep(2)
            attempt += 1
        
        print(f"❌ Transcription job timed out after {max_attempts * 2} seconds")
        return {'success': False, 'error': 'Transcription job timed out'}
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        error_message = e.response['Error']['Message']
        return {'success': False, 'error': f'{error_code}: {error_message}'}
    
    except Exception as e:
        return {'success': False, 'error': f'Unexpected error: {str(e)}'}


def get_transcription_result(job_name: str) -> Dict[str, Any]:
    """
    Retrieve the result of a completed transcription job
    
    Args:
        job_name (str): Name of the transcription job
        
    Returns:
        Dict[str, Any]: Contains 'success' (bool) and 'text' or 'error' (str)
    """
    try:
        job = transcribe_client.get_transcription_job(TranscriptionJobName=job_name)
        
        if job['TranscriptionJob']['TranscriptionJobStatus'] != 'COMPLETED':
            return {'success': False, 'error': 'Job not yet completed'}
        
        # Get transcript from job results
        transcript_uri = job['TranscriptionJob']['Transcript']['TranscriptFileUri']
        
        return {
            'success': True,
            'text': 'Transcription result retrieved',
            'transcript_uri': transcript_uri
        }
        
    except ClientError as e:
        return {'success': False, 'error': f'Error retrieving job: {str(e)}'}
