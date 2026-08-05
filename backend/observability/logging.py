import logging
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Optional

from opentelemetry import trace
from pythonjsonlogger import jsonlogger

from config.settings import get_settings

settings = get_settings()

# Context variables for log context
_trace_id_ctx: ContextVar[Optional[str]] = ContextVar("trace_id", default=None)
_tenant_id_ctx: ContextVar[Optional[str]] = ContextVar("tenant_id", default=None)
_job_id_ctx: ContextVar[Optional[str]] = ContextVar("job_id", default=None)


@dataclass
class LogContext:
    """Context data for logging."""
    trace_id: Optional[str] = None
    tenant_id: Optional[str] = None
    job_id: Optional[str] = None


def configure_logging(service_name: str) -> None:
    """
    Configure structured JSON logging for a service.

    Args:
        service_name: Name of the service (e.g., "fastapi-orchestrator", "celery-worker")
    """
    root_logger = logging.getLogger()
    root_logger.handlers.clear()

    formatter = jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(message)s %(service)s %(trace_id)s %(tenant_id)s %(job_id)s",
        datefmt="%Y-%m-%dT%H:%M:%S.%fZ",
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)

    log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    root_logger.setLevel(log_level)

    class ServiceFilter(logging.Filter):
        def filter(self, record):
            record.service = service_name

            current_span = trace.get_current_span()
            if current_span and current_span.is_recording():
                record.trace_id = format(current_span.get_span_context().trace_id, "032x")
            else:
                record.trace_id = _trace_id_ctx.get(None)

            record.tenant_id = _tenant_id_ctx.get(None)
            record.job_id = _job_id_ctx.get(None)

            return True

    handler.addFilter(ServiceFilter())


def get_logger(name: str) -> logging.Logger:
    """Get a configured logger for the given module name."""
    return logging.getLogger(name)


def set_log_context(
    context: Optional[LogContext] = None,
    *,
    trace_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    job_id: Optional[str] = None,
) -> None:
    """
    Set the logging context for the current execution context.

    Accepts either a LogContext object or individual keyword arguments.
    """
    if context is not None:
        trace_id = trace_id or context.trace_id
        tenant_id = tenant_id or context.tenant_id
        job_id = job_id or context.job_id

    if trace_id:
        _trace_id_ctx.set(trace_id)
    if tenant_id:
        _tenant_id_ctx.set(tenant_id)
    if job_id:
        _job_id_ctx.set(job_id)


def clear_log_context() -> None:
    """Clear the logging context for the current execution context."""
    _trace_id_ctx.set(None)
    _tenant_id_ctx.set(None)
    _job_id_ctx.set(None)


def log_phi_detection(
    tenant_id: str,
    entity_types: list[str],
    file_id: str,
) -> None:
    """Log PHI detection event without logging actual text content."""
    logger = get_logger(__name__)
    logger.warning(
        "PHI detected",
        extra={
            "tenant_id": tenant_id,
            "entity_types": entity_types,
            "file_id": file_id,
            "event": "phi_detection",
        },
    )


def log_cost(
    tenant_id: str,
    agent: str,
    model: str,
    tokens: int,
    cost_usd: float,
    cached: bool,
) -> None:
    """Log cost tracking information."""
    logger = get_logger(__name__)
    logger.info(
        "Cost tracking",
        extra={
            "tenant_id": tenant_id,
            "agent": agent,
            "model": model,
            "tokens": tokens,
            "cost_usd": cost_usd,
            "cached": cached,
            "event": "cost_tracking",
        },
    )
