from celery import Celery, signals
from celery.schedules import crontab
from kombu import Queue

from redis.asyncio import Redis
from config.settings import get_settings
from observability.tracing import extract_trace_id, inject_trace_id, propagate_trace_headers
from queues.queue_names import (
    ALL_QUEUES,
    ANALYTICS_JOBS,
    CONTENT_INTELLIGENCE_JOBS,
    DLQ_ANALYTICS,
    DLQ_CONTENT_INTELLIGENCE,
    DLQ_FEEDBACK,
    DLQ_SOCIAL_MEDIA,
    FEEDBACK_JOBS,
    ORCHESTRATOR_EVENTS,
    SOCIAL_MEDIA_JOBS,
)

settings = get_settings()

# Format Redis cluster URL for Celery
# REDIS_CLUSTER_NODES is comma-separated: redis://host1:port,redis://host2:port,redis://host3:port
redis_nodes = settings.redis_nodes_list
broker_url = f"{redis_nodes[0]}/0"  # Use first node as broker
result_backend = f"{redis_nodes[0]}/1"  # Use first node for results

# Initialize Redis Client
redis_client = Redis.from_url(redis_nodes[0], decode_responses=True)


# Create Celery app
celery_app = Celery(
    "hellohospital",
    broker=broker_url,
    backend=result_backend,
    include=[
        "agents.content_intelligence_agent.tasks",
        "agents.social_media_agent.tasks",
        "agents.social_media_agent.scheduler",
        "agents.feedback_agent.tasks",
        "agents.analytics_agent.tasks",
        "agents.orchestrator.router",
    ],
)

# Celery configuration
celery_app.conf.update(
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=3600,  # 1 hour
    # Time limits
    task_time_limit=600,  # 10 minutes hard limit
    task_soft_time_limit=500,  # ~8.3 minutes soft limit
    # Retries
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_max_retries=3,
    default_retry_delay=60,  # 1 minute
    # Worker settings
    worker_prefetch_multiplier=4,
    worker_disable_rate_limits=True,
    # Routing
    task_default_queue=ORCHESTRATOR_EVENTS,
    task_queues=[
        Queue(CONTENT_INTELLIGENCE_JOBS),
        Queue(SOCIAL_MEDIA_JOBS),
        Queue(FEEDBACK_JOBS),
        Queue(ANALYTICS_JOBS),
        Queue(ORCHESTRATOR_EVENTS),
        Queue(DLQ_CONTENT_INTELLIGENCE),
        Queue(DLQ_SOCIAL_MEDIA),
        Queue(DLQ_FEEDBACK),
        Queue(DLQ_ANALYTICS),
    ],
    task_routes={
        "agents.content_intelligence_agent.tasks.*": {"queue": CONTENT_INTELLIGENCE_JOBS},
        "agents.social_media_agent.tasks.*": {"queue": SOCIAL_MEDIA_JOBS},
        "agents.feedback_agent.tasks.*": {"queue": FEEDBACK_JOBS},
        "agents.analytics_agent.tasks.*": {"queue": ANALYTICS_JOBS},
    },
    # Dead letter queue routing
    task_deadletter_exchange="dlq",
    task_deadletter_routing_key=lambda task_name: task_name.replace(".", "_"),
    # Beat schedule
    beat_schedule={
        "check_scheduled_posts": {
            "task": "check_and_publish",
            "schedule": 300.0,  # Every 5 minutes
            "options": {"queue": SOCIAL_MEDIA_JOBS},
        },
        "poll_engagement": {
            "task": "poll_engagement",
            "schedule": crontab(hour="*/6"),  # Every 6 hours
            "options": {"queue": ANALYTICS_JOBS},
        },
        "weekly_feedback_summary": {
            "task": "weekly_feedback_summary",
            "schedule": crontab(hour=8, minute=0, day_of_week=1),  # Every Monday 8am
            "options": {"queue": FEEDBACK_JOBS},
        },
    },

    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Result backend settings
    result_backend_transport_options={
        "retry_policy": {
            "timeout": 5.0,
            "max_retries": 3,
        }
    },
)


# Task signal to propagate trace context
@signals.before_task_publish.connect
def task_prerun_handler(sender=None, headers=None, body=None, **kwds):
    """
    Propagate trace context to Celery tasks.

    Extracts trace_id from job_message and injects it into the task context.
    """
    # Try to get trace_id from headers (passed in job_message)
    trace_id = headers.get("trace_id") if headers else None

    if trace_id:
        try:
            from opentelemetry import context as otel_context

            ctx = inject_trace_id(trace_id)
            if ctx:
                # attach() returns a token; store it so postrun can detach
                token = otel_context.attach(ctx)
                # Stash token on headers so postrun can retrieve it
                if headers is not None:
                    headers["_otel_ctx_token"] = token
        except Exception:
            pass  # Never crash a task just because of tracing


@signals.after_task_publish.connect
def task_postrun_handler(sender=None, headers=None, body=None, **kwds):
    """
    Clean up trace context after task completes.
    """
    try:
        token = (headers or {}).get("_otel_ctx_token")
        if token is not None:
            from opentelemetry import context as otel_context
            otel_context.detach(token)
    except Exception:
        pass  # Never crash a task just because of tracing cleanup
