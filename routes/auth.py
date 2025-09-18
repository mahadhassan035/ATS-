from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from database import get_db
from models import User, UserRole
from auth import auth_handler
import logging

# Configure logging
logger = logging.getLogger(__name__)

router = APIRouter()
security = HTTPBearer()

# Pydantic models for request/response
class UserSignup(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: UserRole

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str
    
    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

@router.post("/signup", response_model=TokenResponse)
async def signup(user_data: UserSignup, db: Session = Depends(get_db)):
    # Check if user already exists
    existing_user = db.query(User).filter(User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Hash password and create user
    hashed_password = auth_handler.hash_password(user_data.password)
    user = User(
        name=user_data.name,
        email=user_data.email,
        password_hash=hashed_password,
        role=user_data.role
    )
    
    db.add(user)
    db.commit()
    db.refresh(user)
    
    # Generate token
    token = auth_handler.encode_token(user.id, user.role.value)
    
    return TokenResponse(
        access_token=token,
        user=UserResponse(id=user.id, name=user.name, email=user.email, role=user.role.value)
    )

@router.post("/login", response_model=TokenResponse)
async def login(user_data: UserLogin, db: Session = Depends(get_db)):
    # Find user
    user = db.query(User).filter(User.email == user_data.email).first()
    if not user or not auth_handler.verify_password(user_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    # Generate token
    token = auth_handler.encode_token(user.id, user.role.value)
    
    return TokenResponse(
        access_token=token,
        user=UserResponse(id=user.id, name=user.name, email=user.email, role=user.role.value)
    )

# Dependency to get current user from token
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    logger.debug(f"get_current_user called with credentials: {credentials}")
    token = credentials.credentials
    logger.debug(f"Extracted token: {token[:20] if token else 'None'}...")
    
    try:
        current_user_data = auth_handler.get_current_user(token)
        logger.debug(f"Auth handler returned user data: {current_user_data}")
    except HTTPException as e:
        logger.error(f"Auth handler failed: {e.detail}")
        raise
    
    # Convert user_id from string back to int for database query
    try:
        user_id = int(current_user_data["user_id"])
        logger.debug(f"Converted user_id to int: {user_id}")
    except (ValueError, TypeError) as e:
        logger.error(f"Failed to convert user_id to int: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: malformed user ID"
        )
    
    user = db.query(User).filter(User.id == user_id).first()
    logger.debug(f"Database query result: {user}")
    if not user:
        logger.error(f"User not found in database for user_id: {user_id}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    logger.debug(f"Successfully authenticated user: {user.name} (role: {user.role.value})")
    return user

# Dependencies for role-based access
async def get_current_candidate(user: User = Depends(get_current_user)):
    logger.debug(f"get_current_candidate called for user: {user.name} (role: {user.role.value})")
    if user.role != UserRole.CANDIDATE:
        logger.error(f"Access denied: user {user.name} has role {user.role.value}, but candidate role required")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only candidates can access this resource"
        )
    logger.debug(f"Candidate access granted for user: {user.name}")
    return user

async def get_current_recruiter(user: User = Depends(get_current_user)):
    logger.debug(f"get_current_recruiter called for user: {user.name} (role: {user.role.value})")
    if user.role != UserRole.RECRUITER:
        logger.error(f"Access denied: user {user.name} has role {user.role.value}, but recruiter role required")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only recruiters can access this resource"
        )
    logger.debug(f"Recruiter access granted for user: {user.name}")
    return user