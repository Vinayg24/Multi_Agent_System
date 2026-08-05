import uuid
from datetime import datetime
from typing import Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import AuditLog, Tenant
from observability.logging import get_logger

logger = get_logger(__name__)


async def send_transition_notification(
    post_id: uuid.UUID,
    from_state: str,
    to_state: str,
    tenant_id: uuid.UUID,
    post_title: str,
    db: Optional[AsyncSession] = None,
):
    """
    Send a notification when a post transitions states.
    
    Sends a Slack message to the tenant's configured webhook and creates
    an in-app notification record (using AuditLog).
    
    Args:
        post_id: The ID of the post that transitioned
        from_state: The previous state
        to_state: The new state
        tenant_id: The tenant ID
        post_title: The post title/content (truncated)
        db: Optional database session for creating in-app notification
    """
    settings = get_settings()
    
    # Get tenant's webhook URL (could be stored in Tenant model or settings)
    # For now, use the global ALERT_WEBHOOK_URL from settings
    webhook_url = settings.alert_webhook_url
    
    if not webhook_url:
        logger.warning(
            "No webhook URL configured, skipping notification",
            extra={
                "post_id": str(post_id),
                "tenant_id": str(tenant_id),
                "from_state": from_state,
                "to_state": to_state,
            },
        )
        return
    
    # Format the message
    message = f"Post *{post_title}* moved from `{from_state}` to `{to_state}`"
    
    # Send Slack webhook
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            payload = {
                "text": message,
                "blocks": [
                    {
                        "type": "header",
                        "text": {
                            "type": "plain_text",
                            "text": "Post State Transition",
                        },
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": message,
                        },
                    },
                    {
                        "type": "section",
                        "fields": [
                            {
                                "type": "mrkdwn",
                                "text": f"*Post ID:*\n`{str(post_id)[:8]}...`",
                            },
                            {
                                "type": "mrkdwn",
                                "text": f"*Tenant ID:*\n`{str(tenant_id)[:8]}...`",
                            },
                        ],
                    },
                    {
                        "type": "section",
                        "fields": [
                            {
                                "type": "mrkdwn",
                                "text": f"*From:*\n{from_state}",
                            },
                            {
                                "type": "mrkdwn",
                                "text": f"*To:*\n{to_state}",
                            },
                        ],
                    },
                ],
            }
            
            response = await client.post(webhook_url, json=payload)
            response.raise_for_status()
            
            logger.info(
                "Slack notification sent successfully",
                extra={
                    "post_id": str(post_id),
                    "tenant_id": str(tenant_id),
                    "from_state": from_state,
                    "to_state": to_state,
                    "status_code": response.status_code,
                },
            )
            
    except httpx.HTTPError as e:
        logger.error(
            "Failed to send Slack notification",
            extra={
                "post_id": str(post_id),
                "tenant_id": str(tenant_id),
                "from_state": from_state,
                "to_state": to_state,
                "error": str(e),
            },
        )
    except Exception as e:
        logger.error(
            "Unexpected error sending notification",
            extra={
                "post_id": str(post_id),
                "tenant_id": str(tenant_id),
                "error": str(e),
            },
        )
    
    # Create in-app notification record using AuditLog
    if db:
        try:
            notification = AuditLog(
                tenant_id=tenant_id,
                user_id=None,  # System notification
                action="notification",
                resource_type="Post",
                resource_id=post_id,
                details={
                    "type": "state_transition",
                    "message": message,
                    "from_state": from_state,
                    "to_state": to_state,
                    "post_title": post_title,
                },
                created_at=datetime.utcnow(),
            )
            db.add(notification)
            await db.commit()
            
            logger.info(
                "In-app notification created",
                extra={
                    "post_id": str(post_id),
                    "tenant_id": str(tenant_id),
                },
            )
            
        except Exception as e:
            logger.error(
                "Failed to create in-app notification",
                extra={
                    "post_id": str(post_id),
                    "tenant_id": str(tenant_id),
                    "error": str(e),
                },
            )


async def send_alert_notification(
    tenant_id: uuid.UUID,
    alert_type: str,
    message: str,
    severity: str = "info",
    db: Optional[AsyncSession] = None,
):
    """
    Send an alert notification to a tenant.
    
    Args:
        tenant_id: The tenant ID
        alert_type: Type of alert (e.g., "phi_detected", "cost_cap_reached")
        message: The alert message
        severity: Severity level (info, warning, error, critical)
        db: Optional database session for creating in-app notification
    """
    settings = get_settings()
    webhook_url = settings.alert_webhook_url
    
    if not webhook_url:
        logger.warning(
            "No webhook URL configured, skipping alert",
            extra={
                "tenant_id": str(tenant_id),
                "alert_type": alert_type,
            },
        )
        return
    
    # Color mapping for Slack
    severity_colors = {
        "info": "#36a64f",  # green
        "warning": "#ffaa00",  # orange
        "error": "#ff0000",  # red
        "critical": "#000000",  # black
    }
    color = severity_colors.get(severity, "#36a64f")
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            payload = {
                "attachments": [
                    {
                        "color": color,
                        "title": f"Alert: {alert_type}",
                        "text": message,
                        "fields": [
                            {
                                "title": "Severity",
                                "value": severity.upper(),
                                "short": True,
                            },
                            {
                                "title": "Tenant ID",
                                "value": str(tenant_id)[:8] + "...",
                                "short": True,
                            },
                        ],
                        "footer": "HelloHospital AI Platform",
                        "ts": int(datetime.utcnow().timestamp()),
                    }
                ],
            }
            
            response = await client.post(webhook_url, json=payload)
            response.raise_for_status()
            
            logger.info(
                "Alert notification sent successfully",
                extra={
                    "tenant_id": str(tenant_id),
                    "alert_type": alert_type,
                    "severity": severity,
                },
            )
            
    except Exception as e:
        logger.error(
            "Failed to send alert notification",
            extra={
                "tenant_id": str(tenant_id),
                "alert_type": alert_type,
                "error": str(e),
            },
        )
    
    # Create in-app notification
    if db:
        try:
            notification = AuditLog(
                tenant_id=tenant_id,
                user_id=None,
                action="alert",
                resource_type="System",
                resource_id=None,
                details={
                    "type": alert_type,
                    "message": message,
                    "severity": severity,
                },
                created_at=datetime.utcnow(),
            )
            db.add(notification)
            await db.commit()
            
        except Exception as e:
            logger.error(
                "Failed to create in-app alert notification",
                extra={
                    "tenant_id": str(tenant_id),
                    "error": str(e),
                },
            )
