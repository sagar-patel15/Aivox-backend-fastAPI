"""
FastAPI Main Application
AWS Realtime Voicebot Backend - Migrated from Flask to FastAPI
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import logging
import os

# Import configuration
from app.config import settings

# Import routers
from app.routers import auth, agents, conversations, messages, transcribe, webhooks, websockets

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events
    """
    # Startup
    logger.info("🚀 Starting FastAPI application...")
    logger.info(f"📝 App Name: {settings.APP_NAME}")
    logger.info(f"🌐 Environment: {'Development' if settings.DEBUG else 'Production'}")
    
    # Test database connection
    try:
        from app.core.database import get_database
        db = get_database()
        logger.info("✅ MongoDB connection established")
    except Exception as e:
        logger.error(f"❌ MongoDB connection failed: {str(e)}")
    
    # Create uploads folder
    os.makedirs(settings.UPLOAD_FOLDER, exist_ok=True)
    logger.info(f"📁 Upload folder: {settings.UPLOAD_FOLDER}")
    
    yield
    
    # Shutdown
    logger.info("🛑 Shutting down FastAPI application...")
    try:
        from app.core.database import close_database
        close_database()
        logger.info("✅ MongoDB connection closed")
    except:
        pass


# Initialize FastAPI app
app = FastAPI(
   title=settings.APP_NAME,
    description="Real-time voice bot backend with AWS Transcribe and Polly",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)


# Configure CORS - Allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    expose_headers=["Content-Type", "Authorization"]
)


# Include routers
app.include_router(webhooks.router)  # Includes /health and webhook routes
app.include_router(auth.router)
app.include_router(agents.router)
app.include_router(conversations.router)
app.include_router(messages.router)
app.include_router(transcribe.router)
app.include_router(websockets.router)


# Mount static files for uploads
if os.path.exists(settings.UPLOAD_FOLDER):
    app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_FOLDER), name="uploads")


# Root endpoint
@app.get("/")
async def root():
    """
    Root endpoint
    
    Returns:
        Welcome message
    """
    return {
        "message": "AWS Realtime Voicebot API",
        "version": "2.0.0",
        "framework": "FastAPI",
        "docs": "/docs",
        "health": "/health"
    }


# Run with: uvicorn app.main:app --reload --host 0.0.0.0 --port 5000
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level="info"
    )
