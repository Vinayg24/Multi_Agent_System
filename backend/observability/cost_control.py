"""
Cost control for enforcing monthly LLM spending caps.
"""
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import CostTracking
from observability.langfuse_client import MODEL_PRICING
from observability.logging import get_logger

logger = get_logger(__name__)

settings = get_settings()


class CostCheckResult(BaseModel):
    """Result of cost cap check."""
    allowed: bool
    monthly_spend: float
    monthly_cap: float
    reason: str


async def check_cost_cap_before_llm_call(
    tenant_id: uuid.UUID,
    estimated_tokens: int,
    model: str,
    db: AsyncSession,
) -> CostCheckResult:
    """
    Check if tenant has exceeded monthly cost cap before LLM call.
    
    Must be called before EVERY LLM API call.
    
    Args:
        tenant_id: Tenant UUID
        estimated_tokens: Estimated number of tokens for this call
        model: Model name (e.g., "gpt-4o-mini")
        db: Database session
    
    Returns:
        CostCheckResult with allowed status and details
    """
    try:
        # Calculate estimated cost for this call
        pricing = MODEL_PRICING.get(model, {"prompt": 0.0, "completion": 0.0})
        # Assume 50/50 split between prompt and completion for estimation
        estimated_cost = (
            (estimated_tokens * 0.5 / 1_000_000) * pricing["prompt"] +
            (estimated_tokens * 0.5 / 1_000_000) * pricing["completion"]
        )
        
        # Query current month's spend
        current_month_start = datetime.utcnow().replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        
        result = await db.execute(
            select(func.sum(CostTracking.cost_usd))
            .where(CostTracking.tenant_id == tenant_id)
            .where(CostTracking.created_at >= current_month_start)
        )
        monthly_spend = result.scalar() or 0.0
        
        # Get monthly cap (could be per-tenant in future, using global for now)
        monthly_cap = settings.MONTHLY_COST_CAP
        
        # Check if adding this cost would exceed cap
        projected_spend = monthly_spend + estimated_cost
        allowed = projected_spend <= monthly_cap
        
        if not allowed:
            reason = (
                f"Monthly cap ${monthly_cap:.2f} would be exceeded. "
                f"Current spend: ${monthly_spend:.4f}, "
                f"Estimated cost: ${estimated_cost:.4f}, "
                f"Projected: ${projected_spend:.4f}"
            )
            logger.warning(
                "Cost cap exceeded",
                extra={
                    "tenant_id": str(tenant_id),
                    "monthly_spend": monthly_spend,
                    "monthly_cap": monthly_cap,
                    "estimated_cost": estimated_cost,
                    "model": model,
                },
            )
        else:
            reason = "Within monthly cap"
        
        return CostCheckResult(
            allowed=allowed,
            monthly_spend=monthly_spend,
            monthly_cap=monthly_cap,
            reason=reason,
        )
        
    except Exception as e:
        logger.error(
            "Cost cap check failed",
            extra={
                "tenant_id": str(tenant_id),
                "error": str(e),
            },
        )
        # Fail open - allow the call if check fails
        return CostCheckResult(
            allowed=True,
            monthly_spend=0.0,
            monthly_cap=settings.MONTHLY_COST_CAP,
            reason=f"Cost check failed: {str(e)}",
        )


async def get_tenant_monthly_spend(
    tenant_id: uuid.UUID,
    db: AsyncSession,
) -> float:
    """
    Get tenant's current monthly spend.
    
    Args:
        tenant_id: Tenant UUID
        db: Database session
    
    Returns:
        Monthly spend in USD
    """
    try:
        current_month_start = datetime.utcnow().replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        
        result = await db.execute(
            select(func.sum(CostTracking.cost_usd))
            .where(CostTracking.tenant_id == tenant_id)
            .where(CostTracking.created_at >= current_month_start)
        )
        monthly_spend = result.scalar() or 0.0
        
        return monthly_spend
        
    except Exception as e:
        logger.error(
            "Failed to get monthly spend",
            extra={
                "tenant_id": str(tenant_id),
                "error": str(e),
            },
        )
        return 0.0


async def get_tenant_cost_breakdown(
    tenant_id: uuid.UUID,
    db: AsyncSession,
    days: int = 30,
) -> dict:
    """
    Get cost breakdown by agent and model for a tenant.
    
    Args:
        tenant_id: Tenant UUID
        db: Database session
        days: Number of days to look back
    
    Returns:
        Dictionary with cost breakdown
    """
    try:
        threshold_date = datetime.utcnow() - timedelta(days=days)
        
        # Query cost records
        result = await db.execute(
            select(CostTracking)
            .where(CostTracking.tenant_id == tenant_id)
            .where(CostTracking.created_at >= threshold_date)
        )
        costs = result.scalars().all()
        
        # Breakdown by agent
        by_agent = {}
        # Breakdown by model
        by_model = {}
        # Total
        total_cost = 0.0
        total_tokens = 0
        
        for cost in costs:
            total_cost += cost.cost_usd
            total_tokens += cost.tokens
            
            # By agent
            agent = cost.agent
            by_agent[agent] = by_agent.get(agent, 0.0) + cost.cost_usd
            
            # By model
            model = cost.model
            by_model[model] = by_model.get(model, 0.0) + cost.cost_usd
        
        return {
            "total_cost": total_cost,
            "total_tokens": total_tokens,
            "by_agent": by_agent,
            "by_model": by_model,
            "days": days,
        }
        
    except Exception as e:
        logger.error(
            "Failed to get cost breakdown",
            extra={
                "tenant_id": str(tenant_id),
                "error": str(e),
            },
        )
        return {
            "total_cost": 0.0,
            "total_tokens": 0,
            "by_agent": {},
            "by_model": {},
            "days": days,
        }
