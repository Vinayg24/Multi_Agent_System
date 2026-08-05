import json
import uuid
from dataclasses import dataclass
from typing import Optional

from anthropic import Anthropic
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import AuditLog, Feedback, Tenant, User, UserRole
from observability.logging import get_logger

logger = get_logger(__name__)


@dataclass
class EscalationResult:
    """Result of escalation handling."""
    escalated: bool
    escalation_reason: str
    notified_users: list[str]
    claude_recommendation: str


@dataclass
class ClaudeRecommendation:
    """Claude Sonnet escalation recommendation."""
    summary: str
    action: str
    priority: str


class EscalationHandler:
    """Handler for escalating critical feedback to management."""
    
    def __init__(self, tenant_id: uuid.UUID):
        self.settings = get_settings()
        self.tenant_id = tenant_id
        self.client = Anthropic(api_key=self.settings.anthropic_api_key)
    
    async def handle_escalation(
        self,
        feedback_id: uuid.UUID,
        sentiment_result,
        tenant_id: uuid.UUID,
        db: AsyncSession,
    ) -> EscalationResult:
        """
        Handle escalation of critical feedback.
        
        Only runs if requires_escalation is True.
        
        Args:
            feedback_id: The feedback ID to escalate
            sentiment_result: The SentimentResult from analysis
            tenant_id: The tenant ID
            db: Database session
        
        Returns:
            EscalationResult with escalation details
        """
        if not sentiment_result.requires_escalation:
            return EscalationResult(
                escalated=False,
                escalation_reason="Does not meet escalation threshold",
                notified_users=[],
                claude_recommendation="",
            )
        
        try:
            # 1. Call Claude Sonnet for escalation analysis
            recommendation = await self._get_claude_recommendation(
                sentiment_result.category,
                sentiment_result.severity_score,
                sentiment_result.sentiment,
            )
            
            # 2. Get tenant's compliance and content_manager emails
            notified_users = await self._get_notified_users(tenant_id, db)
            
            # 3. Get tenant info for Slack alert
            tenant_query = select(Tenant).where(Tenant.id == tenant_id)
            tenant_result = await db.execute(tenant_query)
            tenant = tenant_result.scalar_one_or_none()
            
            hospital_name = tenant.name if tenant else "Unknown Hospital"
            
            # 4. Send Slack alert to tenant's configured webhook
            await self._send_slack_alert(
                hospital_name,
                sentiment_result.category,
                sentiment_result.severity_score,
                recommendation.action,
                feedback_id,
            )
            
            # 5. Update Feedback record: is_escalated = True
            feedback_query = select(Feedback).where(Feedback.id == feedback_id)
            feedback_result = await db.execute(feedback_query)
            feedback = feedback_result.scalar_one_or_none()
            
            if feedback:
                feedback.is_escalated = True
                await db.commit()
            
            # 6. Create AuditLog entry
            audit_log = AuditLog(
                tenant_id=tenant_id,
                user_id=None,  # System escalation
                action="escalation",
                entity_type="Feedback",
                entity_id=feedback_id,
                details={
                    "category": sentiment_result.category,
                    "severity_score": sentiment_result.severity_score,
                    "sentiment": sentiment_result.sentiment,
                    "recommendation": recommendation.__dict__,
                    "notified_users": notified_users,
                },
                created_at=None,  # Will be set by DB default
            )
            db.add(audit_log)
            await db.commit()
            
            escalation_reason = (
                f"Sentiment: {sentiment_result.sentiment}, "
                f"Severity: {sentiment_result.severity_score}/10, "
                f"Category: {sentiment_result.category}"
            )
            
            logger.info(
                "Feedback escalated successfully",
                extra={
                    "feedback_id": str(feedback_id),
                    "tenant_id": str(tenant_id),
                    "escalation_reason": escalation_reason,
                    "notified_users": notified_users,
                },
            )
            
            return EscalationResult(
                escalated=True,
                escalation_reason=escalation_reason,
                notified_users=notified_users,
                claude_recommendation=json.dumps(recommendation.__dict__),
            )
            
        except Exception as e:
            logger.error(
                "Escalation handling failed",
                extra={
                    "feedback_id": str(feedback_id),
                    "tenant_id": str(tenant_id),
                    "error": str(e),
                },
            )
            return EscalationResult(
                escalated=False,
                escalation_reason=f"Error during escalation: {str(e)}",
                notified_users=[],
                claude_recommendation="",
            )
    
    async def _get_claude_recommendation(
        self,
        category: str,
        severity_score: int,
        sentiment: str,
    ) -> ClaudeRecommendation:
        """Get escalation recommendation from Claude Sonnet."""
        model = "claude-sonnet-4-5"
        max_tokens = 1024
        
        system_prompt = """You are a healthcare crisis management expert. Provide clear, actionable recommendations for escalated patient feedback."""
        
        user_prompt = f"""This is an escalated healthcare feedback that requires management review.

Feedback category: {category}
Severity score: {severity_score}/10
Sentiment: {sentiment}

Provide:
1. A 2-sentence summary for the management team
2. Recommended immediate action (1 sentence)
3. Priority level: HIGH/MEDIUM

Return as JSON: {{"summary": "...", "action": "...", "priority": "HIGH/MEDIUM"}}"""
        
        try:
            message = self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt}
                ],
            )
            
            response_text = message.content[0].text
            result_data = json.loads(response_text)
            
            return ClaudeRecommendation(
                summary=result_data.get("summary", ""),
                action=result_data.get("action", ""),
                priority=result_data.get("priority", "MEDIUM"),
            )
            
        except Exception as e:
            logger.error(
                "Claude recommendation failed",
                extra={"error": str(e)},
            )
            # Return default recommendation
            return ClaudeRecommendation(
                summary="Critical feedback requires immediate management review.",
                action="Review feedback details and determine appropriate response.",
                priority="HIGH",
            )
    
    async def _get_notified_users(self, tenant_id: uuid.UUID, db: AsyncSession) -> list[str]:
        """Get emails of compliance and content_manager users for the tenant."""
        try:
            query = select(User).where(
                User.tenant_id == tenant_id,
                User.role.in_([UserRole.compliance, UserRole.content_manager]),
                User.is_active == True,
            )
            result = await db.execute(query)
            users = result.scalars().all()
            
            return [user.email for user in users]
            
        except Exception as e:
            logger.error(
                "Failed to get notified users",
                extra={"tenant_id": str(tenant_id), "error": str(e)},
            )
            return []
    
    async def _send_slack_alert(
        self,
        hospital_name: str,
        category: str,
        severity_score: int,
        action: str,
        feedback_id: uuid.UUID,
    ):
        """Send Slack alert for escalated feedback."""
        import httpx
        
        webhook_url = self.settings.alert_webhook_url
        
        if not webhook_url:
            logger.warning("No Slack webhook configured for escalation alerts")
            return
        
        dashboard_url = self.settings.app_url or "http://localhost:3000"
        
        try:
            payload = {
                "text": f"🚨 ESCALATED FEEDBACK — {hospital_name}",
                "blocks": [
                    {
                        "type": "header",
                        "text": {
                            "type": "plain_text",
                            "text": "🚨 ESCALATED FEEDBACK ALERT",
                        },
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"*Hospital:* {hospital_name}",
                        },
                    },
                    {
                        "type": "section",
                        "fields": [
                            {
                                "type": "mrkdwn",
                                "text": f"*Category:*\n{category}",
                            },
                            {
                                "type": "mrkdwn",
                                "text": f"*Severity:*\n{severity_score}/10",
                            },
                        ],
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"*Action needed:*\n{action}",
                        },
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"<{dashboard_url}/feedback/{feedback_id}|Review in Dashboard>",
                        },
                    },
                ],
            }
            
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(webhook_url, json=payload)
                response.raise_for_status()
            
            logger.info(
                "Slack escalation alert sent",
                extra={
                    "hospital_name": hospital_name,
                    "feedback_id": str(feedback_id),
                },
            )
            
        except Exception as e:
            logger.error(
                "Failed to send Slack escalation alert",
                extra={
                    "feedback_id": str(feedback_id),
                    "error": str(e),
                },
            )
    
    @staticmethod
    def check_escalation_threshold(sentiment_result, tenant_id: uuid.UUID) -> bool:
        """
        Check if feedback meets escalation threshold.
        
        Default threshold: severity_score >= 7 OR sentiment = "critical"
        Threshold is configurable per tenant (store in tenants table or config).
        
        Args:
            sentiment_result: The SentimentResult from analysis
            tenant_id: The tenant ID for custom threshold lookup
        
        Returns:
            bool: True if escalation is required
        """
        # Default threshold
        default_threshold = 7
        
        # Check if sentiment is critical (always escalate)
        if sentiment_result.sentiment == "critical":
            return True
        
        # Check if severity score meets threshold
        if sentiment_result.severity_score >= default_threshold:
            return True
        
        # TODO: Implement tenant-specific threshold lookup
        # This would query the Tenant table for a custom escalation_threshold field
        # For now, use default threshold
        
        return False
