"""
Role-based access control (RBAC) for FastAPI.

Provides role-based authorization dependencies.
"""
from typing import Callable

from fastapi import Depends, HTTPException, status

from api.middleware.auth import get_current_user
from observability.logging import get_logger

logger = get_logger(__name__)

# Valid roles in the system
VALID_ROLES = [
    "admin",
    "content_manager",
    "reviewer",
    "analyst",
    "read_only",
    "compliance",
]


def require_roles(allowed_roles: list[str]) -> Callable:
    """
    Create a FastAPI dependency that requires specific roles.
    
    Args:
        allowed_roles: List of role names that are allowed to access the endpoint
        
    Returns:
        FastAPI dependency function
        
    Raises:
        HTTPException: 403 if user role is not in allowed_roles
        
    Example:
        @router.get("/admin/tenants")
        async def list_tenants(
            user: dict = Depends(require_roles(["admin"]))
        ):
            ...
    """
    # Validate allowed roles
    for role in allowed_roles:
        if role not in VALID_ROLES:
            raise ValueError(f"Invalid role: {role}. Valid roles: {VALID_ROLES}")
    
    async def role_checker(user: dict = Depends(get_current_user)) -> dict:
        """
        Check if the user's role is in the allowed roles.
        
        Args:
            user: Decoded JWT payload from get_current_user
            
        Returns:
            User payload if role is allowed
            
        Raises:
            HTTPException: 403 if role is not allowed
        """
        user_role = user.get("role")
        user_id = user.get("user_id")
        
        if not user_role:
            logger.warning(f"User {user_id} missing role in token")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User role not found in token",
            )
        
        if user_role not in allowed_roles:
            logger.warning(
                f"User {user_id} with role '{user_role}' denied access. "
                f"Required roles: {allowed_roles}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: one of {allowed_roles}",
            )
        
        logger.debug(
            f"User {user_id} with role '{user_role}' granted access. "
            f"Allowed roles: {allowed_roles}"
        )
        
        return user
    
    return role_checker


# Pre-defined role dependencies for common use cases
require_admin = require_roles(["admin"])
require_content_manager = require_roles(["content_manager", "admin"])
require_reviewer = require_roles(["reviewer", "admin"])
require_analyst = require_roles(["analyst", "admin"])
require_compliance = require_roles(["compliance", "admin"])
require_read_only = require_roles(["read_only", "analyst", "reviewer", "content_manager", "admin"])
require_any_user = require_roles(VALID_ROLES)  # Any authenticated user
