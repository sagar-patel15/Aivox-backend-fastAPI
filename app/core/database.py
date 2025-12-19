"""
MongoDB Database Connection and Configuration
Handles connection to MongoDB Atlas and provides database utilities
"""

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
import os
from dotenv import load_dotenv
import logging

load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

class MongoDBConnection:
    """Singleton class for MongoDB connection management"""
    
    _instance = None
    _client = None
    _db = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MongoDBConnection, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize MongoDB connection"""
        if self._client is None:
            self.connect()
    
    def connect(self):
        """Establish connection to MongoDB Atlas"""
        try:
            mongodb_uri = os.getenv('MONGODB_URI')
            db_name = os.getenv('MONGODB_DB', 'chatbot_db')
            
            if not mongodb_uri:
                logger.error("❌ MONGODB_URI not found in environment variables")
                raise ValueError("MONGODB_URI environment variable is required")
            
            # Create MongoDB client with connection pooling
            self._client = MongoClient(
                mongodb_uri,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=10000,
                retryWrites=True
            )
            
            # Test the connection
            self._client.admin.command('ping')
            logger.info("✅ Successfully connected to MongoDB Atlas")
            
            # Get database
            self._db = self._client[db_name]
            
            # Create indexes for better query performance
            self._create_indexes()
            
        except (ConnectionFailure, ServerSelectionTimeoutError) as e:
            logger.error(f"❌ Failed to connect to MongoDB: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"❌ MongoDB connection error: {str(e)}")
            raise
    
    def _create_indexes(self):
        """Create indexes for collections"""
        try:
            
            # Agents collection indexes
            agents_col = self._db['agents']
            # Partial unique index: enforce uniqueness per user (user_id + name)
            # This allows different users to have agents with the same name
            agents_col.create_index(
                [('user_id', 1), ('name', 1)],
                unique=True,
                partialFilterExpression={'deletedAt': None}
            )
            agents_col.create_index('is_active')
            agents_col.create_index('created_at')
            agents_col.create_index('deletedAt')
            
            # Conversations collection indexes (no messages array anymore)
            conversations_col = self._db['conversations']
            conversations_col.create_index('session_id')
            conversations_col.create_index('agent_id')
            conversations_col.create_index('created_at')
            # Composite index for user_id + agent_id lookups
            conversations_col.create_index([('user_id', 1), ('agent_id', 1)])
            
            # NEW: Messages collection indexes (separate collection)
            messages_col = self._db['messages']
            messages_col.create_index('conversation_id')  # Primary lookup
            messages_col.create_index('timestamp')  # For ordering
            messages_col.create_index([('conversation_id', 1), ('timestamp', 1)])  # Composite for queries
            
            logger.info("✅ Database indexes created successfully")
        except Exception as e:
            logger.warning(f"⚠️ Error creating indexes: {str(e)}")
    
    def get_db(self):
        """Get database instance"""
        if self._db is None:
            self.connect()
        return self._db
    
    def get_client(self):
        """Get MongoDB client instance"""
        if self._client is None:
            self.connect()
        return self._client
    
    def close(self):
        """Close MongoDB connection"""
        if self._client:
            self._client.close()
            self._client = None
            self._db = None
            logger.info("✅ MongoDB connection closed")
    
    def health_check(self):
        """Check if MongoDB connection is healthy"""
        try:
            self._client.admin.command('ping')
            return True, "MongoDB connection is healthy"
        except Exception as e:
            return False, f"MongoDB connection error: {str(e)}"


# Global instance
_db_connection = None

def get_database():
    """Get MongoDB database instance"""
    global _db_connection
    if _db_connection is None:
        _db_connection = MongoDBConnection()
    return _db_connection.get_db()

def get_mongo_client():
    """Get MongoDB client instance"""
    global _db_connection
    if _db_connection is None:
        _db_connection = MongoDBConnection()
    return _db_connection.get_client()

def close_database():
    """Close database connection"""
    global _db_connection
    if _db_connection:
        _db_connection.close()
        _db_connection = None
