"""
OpenTelemetry distributed tracing setup.
"""
from contextlib import contextmanager
from typing import Optional

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, Tracer
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.context import Context

from config.settings import get_settings

settings = get_settings()

# Global tracer provider
_tracer_provider: Optional[TracerProvider] = None


def setup_tracing(service_name: str):
    """
    Initialize OpenTelemetry tracing.

    If OTEL_EXPORTER_ENDPOINT is empty or points to localhost (unreachable
    inside Docker), tracing is set up with a no-op exporter so the app
    starts correctly and response times are not impacted.

    Args:
        service_name: Name of the service (e.g., "fastapi-orchestrator")
    """
    global _tracer_provider

    # Create resource with service name
    resource = Resource.create(
        attributes={
            "service.name": service_name,
            "service.version": "1.0.0",
            "deployment.environment": settings.APP_ENV,
        }
    )

    # Create tracer provider
    _tracer_provider = TracerProvider(resource=resource)

    # Add OTLP exporter only when endpoint is configured AND reachable.
    # Skip localhost/127.0.0.1 — those are unreachable from inside Docker
    # and cause 1-2-4-8-16-32s retry storms that destroy response time.
    endpoint = (settings.OTEL_EXPORTER_ENDPOINT or "").strip()
    is_local = any(h in endpoint for h in ["localhost", "127.0.0.1"])

    if endpoint and not is_local:
        try:
            from opentelemetry.sdk.trace.export import SimpleSpanProcessor
            otlp_exporter = OTLPSpanExporter(
                endpoint=endpoint,
                insecure=True,
            )
            # SimpleSpanProcessor flushes immediately and does NOT spin up
            # a background retry thread, so a broken collector won't block.
            span_processor = SimpleSpanProcessor(otlp_exporter)
            _tracer_provider.add_span_processor(span_processor)
        except Exception as exc:  # noqa: BLE001
            # OTEL misconfiguration must never crash the app
            import logging
            logging.getLogger(__name__).warning(
                f"OTEL exporter setup failed (tracing disabled): {exc}"
            )

    # Set as global tracer provider
    trace.set_tracer_provider(_tracer_provider)

    # Auto-instrument httpx
    HTTPXClientInstrumentor().instrument()

    return _tracer_provider


def get_tracer(name: str) -> Tracer:
    """
    Get a tracer for the given module.
    
    Args:
        name: Name of the module/instrumentation
    
    Returns:
        Tracer instance
    """
    return trace.get_tracer(name)


@contextmanager
def create_span(
    name: str,
    attributes: Optional[dict] = None,
    trace_id: Optional[str] = None,
):
    """
    Create a span with the given name.
    
    Args:
        name: Name of the span
        attributes: Span attributes to add
        trace_id: Optional trace ID to use as parent context
    
    Yields:
        Span object
    """
    tracer = get_tracer(__name__)
    
    # If trace_id provided, try to create context with it
    context = None
    if trace_id:
        context = inject_trace_id(trace_id)
    
    with tracer.start_as_current_span(name, context=context) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        yield span


def extract_trace_id() -> str:
    """
    Get current trace ID as hex string from OpenTelemetry context.
    
    Returns:
        Trace ID as hex string, or empty string if no context
    """
    current_span = trace.get_current_span()
    if current_span and hasattr(current_span, 'context') and current_span.context:
        return format(current_span.context.trace_id, "032x")
    return ""


def inject_trace_id(trace_id: str) -> Context:
    """
    Create a context with the given trace ID.
    
    This allows Celery tasks to continue the same trace.
    
    Args:
        trace_id: Trace ID as hex string
    
    Returns:
        OpenTelemetry Context
    """
    # Convert hex string to int
    trace_id_int = int(trace_id, 16)
    
    # Create a span context with the given trace ID
    from opentelemetry.trace import SpanContext, TraceFlags
    span_context = SpanContext(
        trace_id=trace_id_int,
        span_id=0,  # Will be assigned when span is created
        is_remote=False,
        trace_flags=TraceFlags.DEFAULT,
    )
    
    # Create a context with this span context
    from opentelemetry.trace import set_span_in_context
    from opentelemetry.trace import NonRecordingSpan
    
    span = NonRecordingSpan(span_context)
    context = set_span_in_context(span)
    
    return context


def propagate_trace_headers(headers: dict) -> dict:
    """
    Propagate trace context to HTTP headers.
    
    Args:
        headers: Existing headers dictionary
    
    Returns:
        Headers with trace context added
    """
    propagator = TraceContextTextMapPropagator()
    carrier = {}
    propagator.inject(carrier)
    
    # Add trace headers to existing headers
    for key, value in carrier.items():
        headers[key] = value
    
    return headers


def extract_trace_from_headers(headers: dict) -> Optional[str]:
    """
    Extract trace ID from HTTP headers.
    
    Args:
        headers: HTTP headers dictionary
    
    Returns:
        Trace ID as hex string, or None if not found
    """
    propagator = TraceContextTextMapPropagator()
    ctx = propagator.extract(headers)
    
    if ctx:
        # Get trace ID from context
        from opentelemetry.trace import get_current_span
        span = get_current_span(ctx)
        if span and span.context:
            return format(span.context.trace_id, "032x")
    
    return None
