"""
Tenant isolation middleware for multi-tenancy.
"""
import uuid
from typing import Optional

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Tenant
from database.session import get_db
from observability.logging import get_logger

logger = get_logger(__name__)


class TenantIsolationMiddleware:
    """
    Tenant isolation middleware.
    
    Extracts tenant_id from JWT on every request.
    Adds to request.state.tenant_id.
    Validates tenant exists and is_active=True.
    Returns 403 if tenant is inactive.
    Verifies request path doesn't try to access another tenant's resources.
    """
    
    def __init__(self):
        """Initialize the tenant isolation middleware."""
        self.exempt_paths = {"/health", "/api/v1/auth/login"}
    
    async def __call__(self, request: Request, call_next):
        """
        Process request and apply tenant isolation.
        
        Args:
            request: FastAPI request
            call_next: Next middleware/route handler
        
        Returns:
            Response or HTTPException if tenant validation fails
        """
        # Check if path is exempt
        if request.url.path in self.exempt_paths:
            return await call_next(request)
        
        # Extract tenant_id from JWT (set by auth middleware)
        tenant_id = getattr(request.state, "tenant_id", None)
        
        if not tenant_id:
            # If no tenant_id, skip (auth middleware will handle)
            return await call_next(request)
        
        # Validate tenant exists and is active
        tenant = await self._validate_tenant(tenant_id)
        if not tenant:
            raise HTTPException(
                status_code=403,
                detail="Tenant not found or inactive",
            )
        
        # Add tenant to request state
        request.state.tenant = tenant
        
        # Verify tenant isolation in URL params
        await self._verify_tenant_isolation(request, tenant_id)
        
        response = await call_next(request)
        return response
    
    async def _validate_tenant(self, tenant_id: str) -> Optional[Tenant]:
        """
        Validate tenant exists and is active.
        
        Args:
            tenant_id: Tenant ID string
        
        Returns:
            Tenant object if valid, None otherwise
        """
        try:
            async for db in get_db():
                result = await db.execute(
                    select(Tenant).where(Tenant.id == uuid.UUID(tenant_id))
                )
                tenant = result.scalar_one_or_none()
                
                if tenant and tenant.is_active:
                    return tenant
                
                return None
        except (ValueError, Exception) as e:
            logger.error(
                "Tenant validation failed",
                extra={"tenant_id": tenant_id, "error": str(e)},
            )
            return None
    
    async def _verify_tenant_isolation(self, request: Request, tenant_id: str):
        """
        Verify request doesn't try to access another tenant's resources.
        
        Checks URL path parameters for tenant_id and ensures they match.
        
        Args:
            request: FastAPI request
            tenant_id: Current tenant ID from JWT
        
        Raises:
            HTTPException: If tenant isolation violation detected
        """
        # Get path parameters
        path_params = request.path_params
        
        # Check for tenant_id in path params
        if "tenant_id" in path_params:
            path_tenant_id = path_params["tenant_id"]
            
            if path_tenant_id != tenant_id:
                logger.warning(
                    "Tenant isolation violation detected",
                    extra={
                        "jwt_tenant_id": tenant_id,
                        "path_tenant_id": path_tenant_id,
                        "path": request.url.path,
                    },
                )
                raise HTTPException(
                    status_code=403,
                    detail="Cannot access resources from another tenant",
                )
        
        # Check for other tenant-specific resources (e.g., file_id, post_id, feedback_id)
        # These would need database verification, but for now we check URL params
        resource_params = ["file_id", "post_id", "feedback_id", "job_id"]
        for param in resource_params:
            if param in path_params:
                # In a full implementation, we'd query the database to verify ownership
                # For now, we log and allow (to be implemented with DB checks)
                logger.debug(
                    f"Resource access: {param}={path_params[param]} for tenant {tenant_id}",
                    extra={"tenant_id": tenant_id, "param": param, "value": path_params[param]},
                )
