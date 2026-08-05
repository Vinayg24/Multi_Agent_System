"""
JWT RS256 authentication middleware for FastAPI.

Provides token verification and user authentication dependencies.
"""
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from config.settings import get_settings
from observability.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

security = HTTPBearer()


def verify_token(token: str) -> dict:
    """
    Verify JWT token with RS256 public key from settings.
    
    Args:
        token: JWT token string
        
    Returns:
        Decoded JWT payload
        
    Raises:
        HTTPException: 401 if token is invalid or expired
    """
    try:
        # Decode and verify the token using RS256 algorithm
        payload = jwt.decode(
            token,
            settings.jwt_public_key,
            algorithms=[settings.jwt_algorithm],
            options={
                "verify_aud": False,  # Disable audience verification for flexibility
                "verify_iss": False,  # Disable issuer verification for flexibility
            },
        )
        return payload
    except ExpiredSignatureError:
        logger.warning("Token has expired")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except JWTError as e:
        logger.warning(f"Invalid token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """
    Extract and verify Bearer token from Authorization header.
    
    Args:
        request: FastAPI Request object
        credentials: HTTP Bearer credentials from Authorization header
        
    Returns:
        Decoded JWT payload with tenant_id and role
        
    Raises:
        HTTPException: 401 if token is missing, invalid, or expired
    """
    # Extract token from Bearer credentials
    token = credentials.credentials
    
    # Verify the token
    payload = verify_token(token)
    
    # Extract required claims
    tenant_id = payload.get("tenant_id")
    user_id = payload.get("user_id")
    role = payload.get("role")
    email = payload.get("email")
    
    # Validate required claims
    if not tenant_id:
        logger.warning("Token missing tenant_id claim")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing tenant_id claim",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user_id:
        logger.warning("Token missing user_id claim")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user_id claim",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not role:
        logger.warning("Token missing role claim")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing role claim",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Add tenant_id to request state for use in other middleware/endpoints
    request.state.tenant_id = tenant_id
    request.state.user_id = user_id
    request.state.role = role
    request.state.email = email
    
    logger.debug(
        f"Authenticated user: {user_id}, role: {role}, tenant: {tenant_id}"
    )
    
    # Return the full payload for use in endpoints
    return payload


async def get_optional_user(
    request: Request,
) -> Optional[dict]:
    """
    Optional authentication - extracts token if present but doesn't require it.
    
    Useful for endpoints that work for both authenticated and unauthenticated users.
    
    Args:
        request: FastAPI Request object
        
    Returns:
        Decoded JWT payload if token is present and valid, None otherwise
    """
    # Try to get Authorization header
    auth_header = request.headers.get("Authorization")
    
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    
    try:
        # Extract token
        token = auth_header.split(" ")[1]
        
        # Verify the token
        payload = verify_token(token)
        
        # Add to request state
        tenant_id = payload.get("tenant_id")
        user_id = payload.get("user_id")
        role = payload.get("role")
        email = payload.get("email")
        
        if tenant_id:
            request.state.tenant_id = tenant_id
        if user_id:
            request.state.user_id = user_id
        if role:
            request.state.role = role
        if email:
            request.state.email = email
        
        return payload
    except HTTPException:
        # If token is invalid, just return None (don't raise error)
        return None
