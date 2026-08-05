import json
import uuid
import bcrypt
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from pythonjsonlogger import jsonlogger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1 import admin, analytics, feedback, integrations, platforms, posts, webhooks, ingest
from api.v1 import settings as settings_router
from api.v1.internal import router as internal_router
from api.dependencies import get_current_user
from config.settings import get_settings
from database.models import User, UserRole
from database.session import AsyncSessionLocal, get_db
from observability.logging import get_logger, set_log_context
from observability.tracing import extract_trace_id, setup_tracing

settings = get_settings()
logger = get_logger(__name__)

# FastAPI app
app = FastAPI(
    title="HelloHospital AI Platform",
    version="1.0.0",
    description="Multi-agent AI automation platform for hospital content management",
)

# Setup OpenTelemetry tracing (must be done before middleware)
setup_tracing("fastapi-orchestrator")

# Auto-instrument FastAPI (must be done before middleware)
FastAPIInstrumentor.instrument_app(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600,
)

# JWT Security
security = HTTPBearer()


def create_access_token(data: dict) -> str:
    """Create a JWT access token signed with secret key."""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(hours=settings.JWT_EXPIRY_HOURS)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(
        to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    return encoded_jwt


def verify_token(token: str) -> dict:
    """Verify a JWT token using secret key."""
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_roles(allowed_roles: list[str]):
    """Dependency factory to check if current user has required role."""

    async def role_checker(current_user: dict = Depends(get_current_user)) -> dict:
        user_role = current_user.get("role")
        if user_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user_role}' not authorized. Required: {allowed_roles}",
            )
        return current_user

    return role_checker


# Tenant middleware
@app.middleware("http")
async def tenant_middleware(request: Request, call_next):
    """Extract tenant_id and user_id from JWT and add to request state."""
    # Try to get token from Authorization header
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ")[1]
        try:
            payload = verify_token(token)
            tenant_id = payload.get("tenant_id")
            user_id = payload.get("sub")
            if tenant_id:
                request.state.tenant_id = tenant_id
            if user_id:
                request.state.user_id = user_id
        except HTTPException:
            # Token invalid, continue without tenant_id
            pass
    
    response = await call_next(request)
    return response


# Tracing middleware
@app.middleware("http")
async def tracing_middleware(request: Request, call_next):
    """Add trace_id to log context for every request."""
    # Extract trace_id from OpenTelemetry context
    trace_id = extract_trace_id()
    
    # Add to log context
    if trace_id:
        set_log_context(trace_id=trace_id)
    
    # Also add to request state for use in endpoints
    request.state.trace_id = trace_id
    
    response = await call_next(request)
    
    # Add trace_id to response headers
    if trace_id:
        response.headers["X-Trace-ID"] = trace_id
    
    return response


from fastapi.responses import JSONResponse

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler that returns structured JSON errors."""
    trace_id = str(uuid.uuid4())
    logger.error(
        f"Unhandled exception",
        extra={
            "trace_id": trace_id,
            "error": str(exc),
            "path": request.url.path,
            "method": request.method,
        },
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.APP_ENV == "development" else "An error occurred",
            "trace_id": trace_id,
        }
    )


# Routes
@app.get("/health")
async def health_check():
    """Health check endpoint - no auth required."""
    return {"status": "ok", "version": "1.0.0"}


@app.post("/api/v1/auth/login")
async def login(
    email: str,
    password: str,
    db: AsyncSession = Depends(get_db),
):
    """Login endpoint - validates credentials and returns JWT token."""
    # Query user by email
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    
    if not user or not bcrypt.checkpw(password.encode('utf-8'), user.hashed_password.encode('utf-8')):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive",
        )
    
    # Update last login
    user.last_login = datetime.utcnow()
    await db.commit()
    
    # Create access token
    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "tenant_id": str(user.tenant_id),
        "role": user.role.value,
    }
    access_token = create_access_token(token_data)
    
    logger.info(
        f"User logged in successfully",
        extra={
            "user_id": str(user.id),
            "email": user.email,
            "tenant_id": str(user.tenant_id),
        },
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": user.role.value,
        "tenant_id": str(user.tenant_id),
    }


# Include routers
app.include_router(webhooks.router, prefix="/api/v1", tags=["webhooks"])
app.include_router(posts.router, prefix="/api/v1", tags=["posts"])
app.include_router(ingest.router, prefix="/api/v1", tags=["ingest"])
app.include_router(feedback.router, prefix="/api/v1", tags=["feedback"])
app.include_router(analytics.router, prefix="/api/v1", tags=["analytics"])
app.include_router(admin.router, prefix="/api/v1", tags=["admin"])
app.include_router(internal_router)
app.include_router(integrations.router, prefix="/api/v1", tags=["integrations"])
app.include_router(platforms.router, prefix="/api/v1", tags=["platforms"])
app.include_router(settings_router.router, prefix="/api/v1", tags=["settings"])


# Platform Test Endpoints
@app.get("/api/v1/platforms/credentials")
async def get_platform_credentials(current_user: dict = Depends(get_current_user)):
    """Get all platform credentials (for testing purposes)."""
    return {
        "linkedin": {
            "client_id": settings.LINKEDIN_CLIENT_ID[:10] + "..." if settings.LINKEDIN_CLIENT_ID else "Not configured",
            "client_secret": "***" if settings.LINKEDIN_CLIENT_SECRET else "Not configured",
            "access_token": "***" if settings.LINKEDIN_ACCESS_TOKEN else "Not configured",
            "organization_id": settings.LINKEDIN_ORGANIZATION_ID if settings.LINKEDIN_ORGANIZATION_ID else "Not configured",
        },
        "instagram": {
            "user_id": settings.INSTAGRAM_USER_ID if settings.INSTAGRAM_USER_ID else "Not configured",
            "access_token": "***" if settings.INSTAGRAM_ACCESS_TOKEN else "Not configured",
            "business_account_id": settings.INSTAGRAM_BUSINESS_ACCOUNT_ID if settings.INSTAGRAM_BUSINESS_ACCOUNT_ID else "Not configured",
        },
        "facebook": {
            "page_id": settings.FACEBOOK_PAGE_ID if settings.FACEBOOK_PAGE_ID else "Not configured",
            "access_token": "***" if settings.FACEBOOK_ACCESS_TOKEN else "Not configured",
            "app_id": settings.FACEBOOK_APP_ID if settings.FACEBOOK_APP_ID else "Not configured",
            "app_secret": "***" if settings.FACEBOOK_APP_SECRET else "Not configured",
        },
        "twitter": {
            "api_key": settings.TWITTER_API_KEY[:10] + "..." if settings.TWITTER_API_KEY else "Not configured",
            "api_secret": "***" if settings.TWITTER_API_SECRET else "Not configured",
            "access_token": "***" if settings.TWITTER_ACCESS_TOKEN else "Not configured",
            "access_token_secret": "***" if settings.TWITTER_ACCESS_TOKEN_SECRET else "Not configured",
            "bearer_token": "***" if settings.TWITTER_BEARER_TOKEN else "Not configured",
        },
        "google_drive": {
            "credentials": "***" if settings.GOOGLE_DRIVE_CREDENTIALS else "Not configured",
            "folder_id": settings.GOOGLE_DRIVE_FOLDER_ID if settings.GOOGLE_DRIVE_FOLDER_ID else "Not configured",
        },
    }


@app.post("/api/v1/platforms/test/{platform}")
async def test_platform_connection(platform: str, current_user: dict = Depends(get_current_user)):
    """Test connection to a specific platform."""
    valid_platforms = ["linkedin", "instagram", "facebook", "twitter", "google_drive"]
    
    if platform not in valid_platforms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid platform. Valid platforms: {valid_platforms}"
        )
    
    # Check if credentials are configured
    if platform == "linkedin":
        if not all([settings.LINKEDIN_CLIENT_ID, settings.LINKEDIN_CLIENT_SECRET, settings.LINKEDIN_ACCESS_TOKEN]):
            return {"platform": "linkedin", "status": "error", "message": "LinkedIn credentials not configured"}
        return {"platform": "linkedin", "status": "success", "message": "LinkedIn credentials configured"}
    
    elif platform == "instagram":
        if not all([settings.INSTAGRAM_USER_ID, settings.INSTAGRAM_ACCESS_TOKEN]):
            return {"platform": "instagram", "status": "error", "message": "Instagram credentials not configured"}
        return {"platform": "instagram", "status": "success", "message": "Instagram credentials configured"}
    
    elif platform == "facebook":
        if not all([settings.FACEBOOK_PAGE_ID, settings.FACEBOOK_ACCESS_TOKEN]):
            return {"platform": "facebook", "status": "error", "message": "Facebook credentials not configured"}
        return {"platform": "facebook", "status": "success", "message": "Facebook credentials configured"}
    
    elif platform == "twitter":
        if not all([settings.TWITTER_API_KEY, settings.TWITTER_API_SECRET, settings.TWITTER_BEARER_TOKEN]):
            return {"platform": "twitter", "status": "error", "message": "Twitter credentials not configured"}
        return {"platform": "twitter", "status": "success", "message": "Twitter credentials configured"}
    
    elif platform == "google_drive":
        if not all([settings.GOOGLE_DRIVE_CREDENTIALS, settings.GOOGLE_DRIVE_FOLDER_ID]):
            return {"platform": "google_drive", "status": "error", "message": "Google Drive credentials not configured"}
        return {"platform": "google_drive", "status": "success", "message": "Google Drive credentials configured"}


@app.on_event("startup")
async def startup_event():
    """Log application startup."""
    logger.info(
        "HelloHospital AI Platform starting",
        extra={
            "version": "1.0.0",
            "environment": settings.APP_ENV,
        },
    )


@app.on_event("shutdown")
async def shutdown_event():
    """Log application shutdown."""
    logger.info("HelloHospital AI Platform shutting down")
