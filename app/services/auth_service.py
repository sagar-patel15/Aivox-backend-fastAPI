"""
Authentication Service
Handles user authentication, JWT token generation, and user management
"""

from app.core.database import get_database
from datetime import datetime, timedelta
from bson.objectid import ObjectId
import jwt
import bcrypt
import re
import logging
import os

logger = logging.getLogger(__name__)

class AuthService:
    """Service for managing user authentication"""
    
    def __init__(self):
        self.db = get_database()
        self.users_col = self.db['users']
        self.jwt_secret = os.getenv('JWT_SECRET', 'your-secret-key-change-in-production')
        self.jwt_expiry_hours = int(os.getenv('JWT_EXPIRY_HOURS', 24))
        
        # Create indexes for users collection
        self._create_indexes()
    
    def _create_indexes(self):
        """Create indexes for users collection"""
        try:
            self.users_col.create_index('email', unique=True, sparse=True)
            logger.info("✅ User indexes created")
        except Exception as e:
            logger.warning(f"⚠️ Index creation warning: {str(e)}")
    
    def validate_email(self, email):
        """
        Validate email format
        
        Args:
            email: Email address to validate
            
        Returns:
            True if valid, False otherwise
        """
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return re.match(pattern, email) is not None
    
    def validate_password(self, password):
        """
        Validate password strength
        Requirements:
        - At least 8 characters
        - At least one uppercase letter
        - At least one lowercase letter
        - At least one digit
        - At least one special character
        
        Args:
            password: Password to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if len(password) < 8:
            return False, "Password must be at least 8 characters long"
        
        if not re.search(r'[A-Z]', password):
            return False, "Password must contain at least one uppercase letter"
        
        if not re.search(r'[a-z]', password):
            return False, "Password must contain at least one lowercase letter"
        
        if not re.search(r'\d', password):
            return False, "Password must contain at least one digit"
        
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            return False, "Password must contain at least one special character"
        
        return True, "Password is valid"
    
    def hash_password(self, password):
        """
        Hash password using bcrypt
        
        Args:
            password: Plain text password
            
        Returns:
            Hashed password
        """
        salt = bcrypt.gensalt(rounds=12)
        return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')
    
    def verify_password(self, password, hashed_password):
        """
        Verify password against hash
        
        Args:
            password: Plain text password
            hashed_password: Hashed password from database
            
        Returns:
            True if password matches, False otherwise
        """
        try:
            return bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8'))
        except Exception as e:
            logger.error(f"❌ Error verifying password: {str(e)}")
            return False
    
    def generate_jwt_token(self, user_id, email, role):
        """
        Generate JWT token
        
        Args:
            user_id: User ObjectId
            email: User email
            role: User role (admin, user)
            
        Returns:
            JWT token string
        """
        try:
            payload = {
                'user_id': str(user_id),
                'email': email,
                'role': role,
                'iat': datetime.utcnow(),
                'exp': datetime.utcnow() + timedelta(hours=self.jwt_expiry_hours)
            }
            
            token = jwt.encode(payload, self.jwt_secret, algorithm='HS256')
            logger.info(f"✅ JWT token generated for user: {email}")
            return token
            
        except Exception as e:
            logger.error(f"❌ Error generating JWT token: {str(e)}")
            return None
    
    def verify_jwt_token(self, token):
        """
        Verify JWT token
        
        Args:
            token: JWT token string
            
        Returns:
            Decoded payload if valid, None otherwise
        """
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=['HS256'])
            logger.info(f"✅ JWT token verified for user: {payload.get('email')}")
            return payload
            
        except jwt.ExpiredSignatureError:
            logger.warning("⚠️ JWT token has expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"⚠️ Invalid JWT token: {str(e)}")
            return None
    
    def signup(self, name, email, password, role='user'):
        """
        Register a new user
        
        Args:
            name: User's full name
            email: User's email
            password: User's password (plain text)
            role: User's role (admin, user)
            
        Returns:
            Dictionary with user data and token, or error
        """
        try:
            # Validate inputs
            if not name or not name.strip():
                return {'success': False, 'error': 'Name is required'}
            
            if not self.validate_email(email):
                return {'success': False, 'error': 'Invalid email format'}
            
            is_valid, error_msg = self.validate_password(password)
            if not is_valid:
                return {'success': False, 'error': error_msg}
            
            if role not in ['admin', 'user']:
                return {'success': False, 'error': 'Invalid role. Must be admin or user'}
            
            # Check if email already exists
            existing_user = self.users_col.find_one({'email': email})
            if existing_user:
                return {'success': False, 'error': 'Email already registered'}
            
            # Hash password
            hashed_password = self.hash_password(password)
            
            # Create user document
            user = {
                'name': name.strip(),
                'email': email.lower(),
                'password': hashed_password,
                'role': role,
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
                'is_active': True,
                'deletedAt': None
            }
            
            result = self.users_col.insert_one(user)
            user_id = result.inserted_id
            
            # Generate JWT token
            token = self.generate_jwt_token(user_id, email, role)
            
            logger.info(f"✅ User registered successfully: {email}")
            
            return {
                'success': True,
                'message': 'User registered successfully',
                'token': token,
                'user': {
                    '_id': str(user_id),
                    'name': user['name'],
                    'email': user['email'],
                    'role': user['role']
                }
            }
            
        except Exception as e:
            logger.error(f"❌ Error during signup: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def login(self, email, password):
        """
        Login user and return JWT token
        
        Args:
            email: User's email
            password: User's password (plain text)
            
        Returns:
            Dictionary with token and user data, or error
        """
        try:
            # Validate inputs
            if not email or not password:
                return {'success': False, 'error': 'Email and password are required'}
            
            # Find user by email
            user = self.users_col.find_one({'email': email.lower(), 'deletedAt': None})
            if not user:
                return {'success': False, 'error': 'Invalid email or password'}
            
            # Check if user is active
            if not user.get('is_active', True):
                return {'success': False, 'error': 'User account is inactive'}
            
            # Verify password
            if not self.verify_password(password, user['password']):
                return {'success': False, 'error': 'Invalid email or password'}
            
            # Generate JWT token
            token = self.generate_jwt_token(user['_id'], user['email'], user['role'])
            
            logger.info(f"✅ User logged in successfully: {email}")
            
            return {
                'success': True,
                'message': 'Login successful',
                'token': token,
                'user': {
                    '_id': str(user['_id']),
                    'name': user['name'],
                    'email': user['email'],
                    'role': user['role']
                }
            }
            
        except Exception as e:
            logger.error(f"❌ Error during login: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def get_user_by_id(self, user_id):
        """
        Get user by ID
        
        Args:
            user_id: User ObjectId or string
            
        Returns:
            User document or None
        """
        try:
            if isinstance(user_id, str):
                user_id = ObjectId(user_id)
            
            user = self.users_col.find_one({'_id': user_id, 'deletedAt': None})
            if user:
                user['_id'] = str(user['_id'])
                # Don't return password
                user.pop('password', None)
            return user
            
        except Exception as e:
            logger.error(f"❌ Error getting user: {str(e)}")
            return None
    
    def update_user(self, user_id, **kwargs):
        """
        Update user profile
        
        Args:
            user_id: User ObjectId or string
            **kwargs: Fields to update (name, email, etc.)
            
        Returns:
            Updated user document or None
        """
        try:
            if isinstance(user_id, str):
                user_id = ObjectId(user_id)
            
            # Only allow updating specific fields
            allowed_fields = ['name', 'email']
            update_data = {}
            
            for field in allowed_fields:
                if field in kwargs:
                    update_data[field] = kwargs[field]
            
            if not update_data:
                return None
            
            update_data['updated_at'] = datetime.utcnow()
            
            user = self.users_col.find_one_and_update(
                {'_id': user_id, 'deletedAt': None},
                {'$set': update_data},
                return_document=True
            )
            
            if user:
                user['_id'] = str(user['_id'])
                user.pop('password', None)
                logger.info(f"✅ User updated successfully")
            
            return user
            
        except Exception as e:
            logger.error(f"❌ Error updating user: {str(e)}")
            return None
    
    def delete_user(self, user_id):
        """
        Soft delete user
        
        Args:
            user_id: User ObjectId or string
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if isinstance(user_id, str):
                user_id = ObjectId(user_id)
            
            result = self.users_col.update_one(
                {'_id': user_id, 'deletedAt': None},
                {'$set': {'deletedAt': datetime.utcnow(), 'updated_at': datetime.utcnow()}}
            )
            
            if result.modified_count > 0:
                logger.info(f"✅ User soft-deleted successfully")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"❌ Error deleting user: {str(e)}")
            return False
