"""
Alert management system for monitoring system health and sending notifications.
"""
import asyncio
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from typing import Optional

import httpx
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import CostTracking, Job
from database.session import get_db
from observability.logging import get_logger
from queues.queue_names import (
    ALL_QUEUES,
    DLQ_ANALYTICS,
    DLQ_CONTENT_INTELLIGENCE,
    DLQ_FEEDBACK,
    DLQ_SOCIAL_MEDIA,
)

logger = get_logger(__name__)

settings = get_settings()

# Alert severity levels
SEVERITY_INFO = "INFO"
SEVERITY_WARNING = "WARNING"
SEVERITY_CRITICAL = "CRITICAL"

# Alert emojis
ALERT_EMOJIS = {
    SEVERITY_INFO: "ℹ️",
    SEVERITY_WARNING: "⚠️",
    SEVERITY_CRITICAL: "🚨",
}


class AlertManager:
    """Manager for system alerts and notifications."""
    
    def __init__(self):
        """Initialize the alert manager."""
        self.redis_client = Redis.from_url(settings.redis_nodes_list[0], decode_responses=True)
        self.slack_webhook_url = settings.SLACK_WEBHOOK_URL
        self.compliance_email = settings.COMPLIANCE_EMAIL
    
    async def check_all_alerts(self):
        """
        Run all alert checks.
        
        Celery Beat task, runs every 60 seconds.
        """
        try:
            await self.check_queue_depth()
            await self.check_agent_latency()
            await self.check_llm_cost_per_run()
            await self.check_dlq_size()
            
            logger.info("All alert checks completed")
        except Exception as e:
            logger.error(f"Alert check failed: {e}")
    
    async def check_queue_depth(self):
        """
        Check queue depth for all Celery queues.
        
        If any queue > 500 jobs: send Slack alert.
        """
        try:
            for queue in ALL_QUEUES:
                queue_name = queue.name
                queue_length = await self.redis_client.llen(queue_name)
                
                if queue_length > 500:
                    await self.send_slack_alert(
                        alert_type="Queue Depth",
                        message=f"Queue {queue_name} has {queue_length} pending jobs",
                        severity=SEVERITY_WARNING,
                    )
                    logger.warning(
                        f"Queue depth alert: {queue_name} = {queue_length}",
                        extra={"queue": queue_name, "depth": queue_length},
                    )
        except Exception as e:
            logger.error(f"Queue depth check failed: {e}")
    
    async def check_agent_latency(self):
        """
        Check agent latency by querying job completion times.
        
        If P95 latency > 30 seconds: send alert.
        """
        try:
            async for db in get_db():
                # Query jobs completed in last 5 minutes
                threshold_date = datetime.utcnow() - timedelta(minutes=5)
                
                query = select(Job).where(
                    Job.status == "completed",
                    Job.completed_at >= threshold_date,
                )
                
                result = await db.execute(query)
                jobs = result.scalars().all()
                
                if not jobs:
                    return
                
                # Calculate completion times
                completion_times = []
                for job in jobs:
                    if job.started_at and job.completed_at:
                        duration = (job.completed_at - job.started_at).total_seconds()
                        completion_times.append(duration)
                
                if completion_times:
                    # Calculate P95 latency
                    sorted_times = sorted(completion_times)
                    p95_index = int(len(sorted_times) * 0.95)
                    p95_latency = sorted_times[p95_index] if p95_index < len(sorted_times) else sorted_times[-1]
                    
                    if p95_latency > 30:
                        await self.send_slack_alert(
                            alert_type="Agent Latency",
                            message=f"P95 latency is {p95_latency:.2f}s (threshold: 30s)",
                            severity=SEVERITY_WARNING,
                        )
                        logger.warning(
                            f"High latency detected: P95 = {p95_latency:.2f}s",
                            extra={"p95_latency": p95_latency},
                        )
                
                break
        except Exception as e:
            logger.error(f"Agent latency check failed: {e}")
    
    async def check_llm_cost_per_run(self):
        """
        Check LLM cost per run.
        
        Query cost_tracking for jobs completed in last hour.
        If any single job cost > $0.50: send alert.
        """
        try:
            async for db in get_db():
                # Query costs from last hour
                threshold_date = datetime.utcnow() - timedelta(hours=1)
                
                query = select(CostTracking).where(
                    CostTracking.created_at >= threshold_date,
                )
                
                result = await db.execute(query)
                costs = result.scalars().all()
                
                for cost in costs:
                    if cost.cost_usd > 0.50:
                        await self.send_slack_alert(
                            alert_type="High LLM Cost",
                            message=f"Job cost ${cost.cost_usd:.4f} (threshold: $0.50)\nAgent: {cost.agent}\nModel: {cost.model}",
                            severity=SEVERITY_WARNING,
                            tenant_id=str(cost.tenant_id),
                        )
                        logger.warning(
                            f"High cost detected: ${cost.cost_usd:.4f}",
                            extra={
                                "tenant_id": str(cost.tenant_id),
                                "agent": cost.agent,
                                "model": cost.model,
                                "cost_usd": cost.cost_usd,
                            },
                        )
                
                break
        except Exception as e:
            logger.error(f"LLM cost check failed: {e}")
    
    async def check_dlq_size(self):
        """
        Check dead letter queue sizes.
        
        If any DLQ > 10 items: send alert with queue name.
        """
        try:
            dlq_queues = [
                DLQ_ANALYTICS,
                DLQ_CONTENT_INTELLIGENCE,
                DLQ_FEEDBACK,
                DLQ_SOCIAL_MEDIA,
            ]
            
            for dlq in dlq_queues:
                queue_name = dlq.name
                queue_length = await self.redis_client.llen(queue_name)
                
                if queue_length > 10:
                    await self.send_slack_alert(
                        alert_type="Dead Letter Queue",
                        message=f"DLQ {queue_name} has {queue_length} items",
                        severity=SEVERITY_CRITICAL,
                    )
                    logger.error(
                        f"DLQ alert: {queue_name} = {queue_length}",
                        extra={"queue": queue_name, "depth": queue_length},
                    )
        except Exception as e:
            logger.error(f"DLQ size check failed: {e}")
    
    async def alert_phi_detection(
        self,
        tenant_id: str,
        file_id: str,
        entity_types: list[str],
    ):
        """
        Immediately send alert when PHI is detected.
        
        Sends to BOTH Slack AND compliance email.
        This is the only synchronous alert.
        
        Args:
            tenant_id: Tenant ID
            file_id: File ID
            entity_types: List of PHI entity types detected
        """
        try:
            message = (
                f"PHI DETECTED\n"
                f"Tenant: {tenant_id}\n"
                f"File: {file_id}\n"
                f"Entities: {', '.join(entity_types)}\n"
                f"Action: Content quarantined"
            )
            
            # Send to Slack
            await self.send_slack_alert(
                alert_type="PHI Detection",
                message=message,
                severity=SEVERITY_CRITICAL,
                tenant_id=tenant_id,
            )
            
            # Send to compliance email
            await self.send_email_alert(
                to=self.compliance_email,
                subject=f"🚨 PHI DETECTED - Tenant {tenant_id}",
                body=message,
            )
            
            logger.critical(
                "PHI detection alert sent",
                extra={
                    "tenant_id": tenant_id,
                    "file_id": file_id,
                    "entity_types": entity_types,
                },
            )
        except Exception as e:
            logger.error(f"PHI alert failed: {e}")
    
    async def send_slack_alert(
        self,
        alert_type: str,
        message: str,
        severity: str,
        tenant_id: Optional[str] = None,
    ):
        """
        Send alert to Slack webhook.
        
        Args:
            alert_type: Type of alert
            message: Alert message
            severity: INFO, WARNING, or CRITICAL
            tenant_id: Optional tenant ID
        """
        if not self.slack_webhook_url:
            logger.warning("Slack webhook URL not configured")
            return
        
        emoji = ALERT_EMOJIS.get(severity, "ℹ️")
        timestamp = datetime.utcnow().isoformat()
        
        # Format message
        slack_message = (
            f"{emoji} *{severity}* — {alert_type}\n"
            f"{message}\n"
            f"Timestamp: {timestamp}"
        )
        
        if tenant_id:
            slack_message += f"\nTenant: {tenant_id}"
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.slack_webhook_url,
                    json={"text": slack_message},
                    timeout=10.0,
                )
                response.raise_for_status()
                
                logger.info(
                    "Slack alert sent",
                    extra={
                        "alert_type": alert_type,
                        "severity": severity,
                        "tenant_id": tenant_id,
                    },
                )
        except Exception as e:
            logger.error(f"Failed to send Slack alert: {e}")
    
    async def send_email_alert(
        self,
        to: str,
        subject: str,
        body: str,
    ):
        """
        Send email alert.
        
        Used for PHI alerts only.
        
        Args:
            to: Recipient email address
            subject: Email subject
            body: Email body
        """
        if not settings.SMTP_HOST:
            logger.warning("SMTP not configured")
            return
        
        try:
            msg = MIMEText(body)
            msg["Subject"] = subject
            msg["From"] = settings.SMTP_FROM
            msg["To"] = to
            
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
            
            logger.info(
                "Email alert sent",
                extra={"to": to, "subject": subject},
            )
        except Exception as e:
            logger.error(f"Failed to send email alert: {e}")


# Global alert manager instance
_alert_manager: Optional[AlertManager] = None


def get_alert_manager() -> AlertManager:
    """Get the global alert manager instance."""
    global _alert_manager
    if _alert_manager is None:
        _alert_manager = AlertManager()
    return _alert_manager
