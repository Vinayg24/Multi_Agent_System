"""
Langfuse client for tracking LLM calls.
"""
import asyncio
import uuid
from functools import wraps
from typing import Optional, Callable, Any

from langfuse import Langfuse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import CostTracking
from database.session import get_db
from observability.logging import get_logger

logger = get_logger(__name__)

# Model pricing (approximate prices per 1M tokens)
MODEL_PRICING = {
    "gpt-4o-mini": {"prompt": 0.15, "completion": 0.60},
    "gpt-4o": {"prompt": 2.50, "completion": 10.00},
    "gpt-4-turbo": {"prompt": 10.00, "completion": 30.00},
    "gpt-4": {"prompt": 30.00, "completion": 60.00},
    "claude-haiku-4-5": {"prompt": 0.25, "completion": 1.25},
    "claude-sonnet-4-5": {"prompt": 3.00, "completion": 15.00},
    "claude-opus-4-5": {"prompt": 15.00, "completion": 75.00},
    "gemini-flash": {"prompt": 0.075, "completion": 0.30},
    "gemini-pro": {"prompt": 0.50, "completion": 1.50},
}


class LangfuseTracker:
    """Tracker for logging all LLM calls to Langfuse."""
    
    def __init__(self):
        """Initialize Langfuse client with credentials from settings."""
        settings = get_settings()
        self.client = Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            host=settings.LANGFUSE_HOST,
        )
        self._db: Optional[AsyncSession] = None
    
    async def track_llm_call(
        self,
        trace_id: str,
        agent_name: str,
        model: str,
        prompt: str,
        response: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: Optional[float] = None,
        tenant_id: Optional[str] = None,
        cached: bool = False,
        metadata: Optional[dict] = None,
    ):
        """
        Track an LLM call in Langfuse and PostgreSQL.
        
        Args:
            trace_id: Trace ID to link to the full job trace
            agent_name: Name of the agent calling the LLM
            model: Model name (e.g., "gpt-4o-mini")
            prompt: The prompt sent to the LLM
            response: The response from the LLM
            prompt_tokens: Number of prompt tokens
            completion_tokens: Number of completion tokens
            cost_usd: Cost in USD (calculated if not provided)
            tenant_id: Tenant ID for cost tracking
            cached: Whether the response was cached
            metadata: Additional metadata to attach
        """
        total_tokens = prompt_tokens + completion_tokens
        
        # Calculate cost if not provided
        if cost_usd is None:
            cost_usd = self._calculate_cost(model, prompt_tokens, completion_tokens)
        
        # Truncate prompt and response to 10000 chars
        truncated_prompt = prompt[:10000]
        truncated_response = response[:10000]
        
        # Create Langfuse generation
        generation = self.client.generation(
            name=f"{agent_name}_{model}",
            trace_id=trace_id,
            model=model,
            input=truncated_prompt,
            output=truncated_response,
            usage={
                "promptTokens": prompt_tokens,
                "completionTokens": completion_tokens,
                "totalTokens": total_tokens,
            },
            metadata={
                "tenant_id": tenant_id,
                "agent_name": agent_name,
                "cached": cached,
                **(metadata or {}),
            },
        )
        
        # Write to cost_tracking table in PostgreSQL
        if tenant_id:
            await self._write_to_cost_tracking(
                tenant_id=tenant_id,
                agent_name=agent_name,
                model=model,
                tokens=total_tokens,
                cost_usd=cost_usd,
                cached=cached,
            )
        
        # Flush asynchronously (don't block)
        asyncio.create_task(self._flush_async())
        
        logger.info(
            "LLM call tracked",
            extra={
                "trace_id": trace_id,
                "agent_name": agent_name,
                "model": model,
                "tokens": total_tokens,
                "cost_usd": cost_usd,
                "cached": cached,
            },
        )
    
    def _calculate_cost(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        """
        Calculate cost based on model pricing.
        
        Args:
            model: Model name
            prompt_tokens: Number of prompt tokens
            completion_tokens: Number of completion tokens
        
        Returns:
            Cost in USD
        """
        pricing = MODEL_PRICING.get(model, {"prompt": 0.0, "completion": 0.0})
        prompt_cost = (prompt_tokens / 1_000_000) * pricing["prompt"]
        completion_cost = (completion_tokens / 1_000_000) * pricing["completion"]
        return prompt_cost + completion_cost
    
    async def _write_to_cost_tracking(
        self,
        tenant_id: str,
        agent_name: str,
        model: str,
        tokens: int,
        cost_usd: float,
        cached: bool,
    ):
        """
        Write cost record to PostgreSQL.
        
        Args:
            tenant_id: Tenant ID
            agent_name: Agent name
            model: Model name
            tokens: Total tokens
            cost_usd: Cost in USD
            cached: Whether cached
        """
        try:
            async for db in get_db():
                cost_record = CostTracking(
                    tenant_id=uuid.UUID(tenant_id),
                    agent=agent_name,
                    model=model,
                    tokens=tokens,
                    cost_usd=cost_usd,
                    is_cached=cached,
                )
                db.add(cost_record)
                await db.commit()
                break
        except Exception as e:
            logger.error(
                "Failed to write to cost_tracking",
                extra={"error": str(e), "tenant_id": tenant_id},
            )
    
    async def _flush_async(self):
        """Flush Langfuse client asynchronously."""
        try:
            self.client.flush()
        except Exception as e:
            logger.error(
                "Failed to flush Langfuse client",
                extra={"error": str(e)},
            )


# Global tracker instance
_tracker: Optional[LangfuseTracker] = None


def get_tracker() -> LangfuseTracker:
    """Get the global Langfuse tracker instance."""
    global _tracker
    if _tracker is None:
        _tracker = LangfuseTracker()
    return _tracker


def track_llm_cost(
    agent_name: str,
    model: str,
    tenant_id_param: str = "tenant_id",
):
    """
    Decorator to automatically track LLM calls.
    
    Args:
        agent_name: Name of the agent
        model: Model name (can be a string or a callable that returns the model)
        tenant_id_param: Parameter name for tenant_id in the wrapped function
    
    Usage:
        @track_llm_cost(agent_name="content_intelligence", model="gpt-4o-mini")
        async def generate_content(tenant_id: str, prompt: str):
            # LLM call here
            pass
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs) -> Any:
            # Extract tenant_id from kwargs
            tenant_id = kwargs.get(tenant_id_param)
            
            # Get trace_id from context or generate one
            from observability.tracing import extract_trace_id
            trace_id = extract_trace_id() or str(uuid.uuid4())
            
            # Call the function
            result = await func(*args, **kwargs)
            
            # Extract LLM call details from result if it's a dict
            # Expected result format: {"response": str, "prompt_tokens": int, "completion_tokens": int, ...}
            if isinstance(result, dict):
                prompt = result.get("prompt", "")
                response = result.get("response", "")
                prompt_tokens = result.get("prompt_tokens", 0)
                completion_tokens = result.get("completion_tokens", 0)
                cost_usd = result.get("cost_usd")
                cached = result.get("cached", False)
                metadata = result.get("metadata", {})
                
                # Get actual model if it's a callable
                actual_model = model if isinstance(model, str) else model(result)
                
                # Track the call
                tracker = get_tracker()
                await tracker.track_llm_call(
                    trace_id=trace_id,
                    agent_name=agent_name,
                    model=actual_model,
                    prompt=prompt,
                    response=response,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cost_usd=cost_usd,
                    tenant_id=tenant_id,
                    cached=cached,
                    metadata=metadata,
                )
            
            return result
        return async_wrapper
    return decorator
