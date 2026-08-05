import json
import uuid
from datetime import datetime, timedelta
from typing import Optional

from anthropic import Anthropic
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import AIRecommendation, CostTracking, Feedback, Sentiment, Tenant
from observability.langfuse_client import get_tracker
from observability.logging import get_logger
from observability.tracing import extract_trace_id
from queues.queue_names import ANALYTICS_JOBS

logger = get_logger(__name__)


class SentimentResult(BaseModel):
    """Result of sentiment analysis."""
    sentiment: str = Field(..., description="positive/neutral/negative/critical")
    sentiment_score: float = Field(..., ge=0.0, le=1.0, description="0.0 to 1.0, higher = more positive")
    category: str = Field(..., description="service/doctor/facility/billing/food/other")
    severity_score: int = Field(..., ge=1, le=10, description="1-10, 10 = most severe negative")
    action_items: list[str] = Field(..., description="2-3 concrete action items")
    requires_escalation: bool = Field(..., description="Whether escalation is required")


class SentimentAnalyzer:
    """Analyzer for healthcare feedback sentiment using Claude Haiku."""
    
    # Claude Haiku pricing (per 1M tokens as of 2024)
    PRICING = {
        "claude-haiku-4-5": {
            "input": 0.00025,
            "output": 0.00125,
        }
    }
    
    def __init__(self, tenant_id: Optional[uuid.UUID] = None):
        self.settings = get_settings()
        self.tenant_id = tenant_id
        self.client = Anthropic(api_key=self.settings.anthropic_api_key)
    
    async def analyze(
        self,
        feedback_text: str,
        source: str,
        tenant_id: uuid.UUID,
        db: AsyncSession,
    ) -> SentimentResult:
        """
        Analyze feedback sentiment using Claude Haiku.
        
        Args:
            feedback_text: The feedback text to analyze
            source: The source of the feedback
            tenant_id: The tenant ID
            db: Database session for cost tracking
        
        Returns:
            SentimentResult with analysis details
        """
        system_prompt = """You are a healthcare feedback analyst. Analyze patient feedback accurately and professionally."""
        
        user_prompt = f"""Analyze this healthcare feedback and return ONLY valid JSON with these exact fields:
{{
  "sentiment": "positive|neutral|negative|critical",
  "sentiment_score": 0.0-1.0,
  "category": "service|doctor|facility|billing|food|other",
  "severity_score": 1-10,
  "action_items": ["list of 2-3 specific actionable items"],
  "requires_escalation": true|false
}}

Escalate if: sentiment=critical OR severity_score >= 7

Feedback: {feedback_text}"""
        
        model = "claude-haiku-4-5"
        max_tokens = 1024
        
        try:
            # Call Claude Haiku API
            message = self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt}
                ],
            )
            
            # Extract response text
            response_text = message.content[0].text
            
            # Parse JSON response
            try:
                result_data = json.loads(response_text)
                result = SentimentResult(**result_data)
            except (json.JSONDecodeError, ValueError) as e:
                logger.warning(
                    "JSON parsing failed, retrying with cleaner prompt",
                    extra={"error": str(e), "response": response_text[:200]},
                )
                # Retry once with cleaner prompt
                result = await self._retry_analyze(feedback_text, model, max_tokens)
            
            # Track tokens and cost
            input_tokens = message.usage.input_tokens
            output_tokens = message.usage.output_tokens
            
            cost = self._calculate_cost(model, input_tokens, output_tokens)
            
            # Track with Langfuse
            tracker = get_tracker()
            trace_id = extract_trace_id() or str(uuid.uuid4())
            await tracker.track_llm_call(
                trace_id=trace_id,
                agent_name="feedback_agent",
                model=model,
                prompt=user_prompt,
                response=response_text,
                prompt_tokens=input_tokens,
                completion_tokens=output_tokens,
                cost_usd=cost,
                tenant_id=str(tenant_id),
                cached=False,
                metadata={"source": source},
            )
            
            # Store cost tracking
            cost_record = CostTracking(
                tenant_id=tenant_id,
                agent_name="feedback_agent",
                model_used=model,
                prompt_tokens=input_tokens,
                completion_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                cost_usd=cost,
                cached=False,
            )
            db.add(cost_record)
            await db.commit()
            
            logger.info(
                "Sentiment analysis completed",
                extra={
                    "tenant_id": str(tenant_id),
                    "sentiment": result.sentiment,
                    "sentiment_score": result.sentiment_score,
                    "category": result.category,
                    "severity_score": result.severity_score,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "cost_usd": cost,
                },
            )
            
            return result
            
        except Exception as e:
            logger.error(
                "Sentiment analysis failed",
                extra={
                    "tenant_id": str(tenant_id),
                    "error": str(e),
                },
            )
            # Return default neutral result on failure
            return SentimentResult(
                sentiment="neutral",
                sentiment_score=0.5,
                category="other",
                severity_score=1,
                action_items=["Review feedback manually"],
                requires_escalation=False,
            )
    
    async def _retry_analyze(
        self,
        feedback_text: str,
        model: str,
        max_tokens: int,
    ) -> SentimentResult:
        """Retry analysis with a cleaner prompt for JSON parsing."""
        cleaner_prompt = f"""Return ONLY this JSON structure with the analysis of the feedback:
{{
  "sentiment": "positive",
  "sentiment_score": 0.7,
  "category": "service",
  "severity_score": 3,
  "action_items": ["Action 1", "Action 2"],
  "requires_escalation": false
}}

Feedback to analyze: {feedback_text}"""
        
        message = self.client.messages.create(
            model=model,
            max_tokens=max_tokens,
            messages=[
                {"role": "user", "content": cleaner_prompt}
            ],
        )
        
        response_text = message.content[0].text
        result_data = json.loads(response_text)
        return SentimentResult(**result_data)
    
    def _calculate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Calculate cost based on token usage."""
        pricing = self.PRICING.get(model, self.PRICING["claude-haiku-4-5"])
        input_cost = (input_tokens / 1_000_000) * pricing["input"]
        output_cost = (output_tokens / 1_000_000) * pricing["output"]
        return input_cost + output_cost


async def weekly_summary(db: AsyncSession):
    """
    Generate weekly feedback summary for each tenant.
    
    Runs every Monday 8am via Celery Beat.
    Queries all feedback from past 7 days for each tenant.
    Calls GPT-4o-mini to generate a structured weekly report.
    Stores as AIRecommendation record.
    """
    from openai import AsyncOpenAI
    
    settings = get_settings()
    openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
    
    try:
        # Get all active tenants
        tenant_query = select(Tenant).where(Tenant.is_active == True)
        tenant_result = await db.execute(tenant_query)
        tenants = tenant_result.scalars().all()
        
        # Calculate date range (past 7 days)
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=7)
        
        for tenant in tenants:
            try:
                # Query feedback from past 7 days
                feedback_query = select(Feedback).where(
                    Feedback.tenant_id == tenant.id,
                    Feedback.received_at >= start_date,
                    Feedback.received_at <= end_date,
                )
                feedback_result = await db.execute(feedback_query)
                feedback_list = feedback_result.scalars().all()
                
                if not feedback_list:
                    logger.info(
                        "No feedback for weekly summary",
                        extra={"tenant_id": str(tenant.id)},
                    )
                    continue
                
                # Calculate statistics
                total_count = len(feedback_list)
                positive_count = sum(1 for f in feedback_list if f.sentiment == Sentiment.positive)
                negative_count = sum(1 for f in feedback_list if f.sentiment == Sentiment.negative)
                critical_count = sum(1 for f in feedback_list if f.sentiment == Sentiment.critical)
                
                positive_pct = (positive_count / total_count * 100) if total_count > 0 else 0
                negative_pct = (negative_count / total_count * 100) if total_count > 0 else 0
                
                # Prepare feedback summaries for AI
                feedback_summaries = [
                    f"- {f.sentiment.value}: {f.original_text[:200]}..."
                    for f in feedback_list[:50]  # Limit to 50 for context
                ]
                
                # Call GPT-4o-mini for weekly report
                system_prompt = """You are a healthcare analytics expert. Generate a structured weekly feedback report."""
                
                user_prompt = f"""Generate a weekly feedback summary report in JSON format with these exact fields:
{{
  "total_count": integer,
  "positive_pct": float,
  "negative_pct": float,
  "top_categories": ["category1", "category2", "category3"],
  "key_themes": ["theme1", "theme2", "theme3"],
  "recommended_actions": ["action1", "action2", "action3"]
}}

Feedback data:
- Total feedback: {total_count}
- Positive: {positive_pct}%, Negative: {negative_pct}%
- Critical issues: {critical_count}

Sample feedback:
{chr(10).join(feedback_summaries[:20])}"""
                
                response = await openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format={"type": "json_object"},
                    max_tokens=1024,
                )
                
                report_data = json.loads(response.choices[0].message.content)
                
                # Track with Langfuse
                if hasattr(response, "usage"):
                    tracker = get_tracker()
                    trace_id = extract_trace_id() or str(uuid.uuid4())
                    await tracker.track_llm_call(
                        trace_id=trace_id,
                        agent_name="feedback_agent",
                        model="gpt-4o-mini",
                        prompt=user_prompt,
                        response=response.choices[0].message.content,
                        prompt_tokens=response.usage.prompt_tokens if hasattr(response.usage, "prompt_tokens") else 0,
                        completion_tokens=response.usage.completion_tokens if hasattr(response.usage, "completion_tokens") else 0,
                        cost_usd=response.usage.total_tokens * 0.15 / 1_000_000 if hasattr(response.usage, "total_tokens") else 0,
                        tenant_id=str(tenant.id),
                        cached=False,
                        metadata={"task": "weekly_summary"},
                    )
                
                # Store as AIRecommendation
                recommendation = AIRecommendation(
                    tenant_id=tenant.id,
                    recommendation=json.dumps(report_data, indent=2),
                    recommended_topics=report_data.get("key_themes", []),
                    recommended_formats=["weekly_report"],
                    based_on_posts=[],
                    applied=False,
                )
                db.add(recommendation)
                await db.commit()
                
                logger.info(
                    "Weekly summary generated",
                    extra={
                        "tenant_id": str(tenant.id),
                        "total_count": total_count,
                        "positive_pct": positive_pct,
                    },
                )
                
                # TODO: Send email to analyst if configured
                # This would require email configuration in settings
                
            except Exception as e:
                logger.error(
                    "Weekly summary failed for tenant",
                    extra={
                        "tenant_id": str(tenant.id),
                        "error": str(e),
                    },
                )
                await db.rollback()
        
        logger.info("Weekly summary task completed")
        
    except Exception as e:
        logger.error(
            "Weekly summary task failed",
            extra={"error": str(e)},
        )
