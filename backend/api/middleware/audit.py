"""
Audit middleware for logging non-GET requests to AuditLog table.
"""
import uuid
from datetime import datetime
from typing import Optional

from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import AuditLog
from database.session import get_db
from observability.logging import get_logger
from observability.tracing import extract_trace_id

logger = get_logger(__name__)


class AuditMiddleware:
    """
    Audit middleware for logging non-GET requests.
    
    Logs every non-GET request to AuditLog table.
    Fields: user_id, action (method + path), entity from path params,
            ip_address, trace_id, status_code.
    Runs after response to include status code.
    """
    
    def __init__(self):
        """Initialize the audit middleware."""
        self.exempt_paths = {"/health"}
    
    async def __call__(self, request: Request, call_next):
        """
        Process request and log audit trail.
        
        Args:
            request: FastAPI request
            call_next: Next middleware/route handler
        
        Returns:
            Response
        """
        # Check if path is exempt
        if request.url.path in self.exempt_paths:
            return await call_next(request)
        
        # Only log non-GET requests
        if request.method == "GET":
            return await call_next(request)
        
        # Get request info
        user_id = getattr(request.state, "user_id", None)
        tenant_id = getattr(request.state, "tenant_id", None)
        ip_address = self._get_client_ip(request)
        trace_id = extract_trace_id() or str(uuid.uuid4())
        
        # Get action (method + path)
        action = f"{request.method} {request.url.path}"
        
        # Get entity from path params
        entity = self._extract_entity(request)
        
        # Process request
        response = await call_next(request)
        
        # Log audit trail after response (includes status code)
        await self._log_audit(
            user_id=user_id,
            tenant_id=tenant_id,
            action=action,
            entity=entity,
            ip_address=ip_address,
            trace_id=trace_id,
            status_code=response.status_code,
        )
        
        return response
    
    def _get_client_ip(self, request: Request) -> str:
        """
        Get client IP address from request.
        
        Args:
            request: FastAPI request
        
        Returns:
            Client IP address
        """
        # Check for forwarded headers (behind proxy)
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        # Check for real IP header
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip
        
        # Fall back to direct connection
        if request.client:
            return request.client.host
        
        return "unknown"
    
    def _extract_entity(self, request: Request) -> Optional[str]:
        """
        Extract entity from path parameters.
        
        Args:
            request: FastAPI request
        
        Returns:
            Entity string or None
        """
        path_params = request.path_params
        
        # Look for common entity identifiers
        entity_params = ["file_id", "post_id", "feedback_id", "job_id", "tenant_id"]
        
        for param in entity_params:
            if param in path_params:
                return f"{param}:{path_params[param]}"
        
        # If no specific entity, use the path
        return request.url.path
    
    async def _log_audit(
        self,
        user_id: Optional[str],
        tenant_id: Optional[str],
        action: str,
        entity: Optional[str],
        ip_address: str,
        trace_id: str,
        status_code: int,
    ):
        """
        Log audit trail to database.
        
        Args:
            user_id: User ID from JWT
            tenant_id: Tenant ID from JWT
            action: Action performed (method + path)
            entity: Entity affected
            ip_address: Client IP address
            trace_id: Trace ID
            status_code: HTTP status code
        """
        try:
            async for db in get_db():
                audit_log = AuditLog(
                    user_id=uuid.UUID(user_id) if user_id else None,
                    tenant_id=uuid.UUID(tenant_id) if tenant_id else None,
                    action=action,
                    entity=entity,
                    ip_address=ip_address,
                    trace_id=trace_id,
                    status_code=status_code,
                    timestamp=datetime.utcnow(),
                )
                db.add(audit_log)
                await db.commit()
                
                logger.info(
                    "Audit log recorded",
                    extra={
                        "user_id": user_id,
                        "tenant_id": tenant_id,
                        "action": action,
                        "entity": entity,
                        "ip_address": ip_address,
                        "trace_id": trace_id,
                        "status_code": status_code,
                    },
                )
                break
        except Exception as e:
            logger.error(
                "Failed to log audit trail",
                extra={
                    "user_id": user_id,
                    "tenant_id": tenant_id,
                    "action": action,
                    "error": str(e),
                },
            )
