# Queue name constants for HelloHospital AI Platform

CONTENT_INTELLIGENCE_JOBS = "content_intelligence_jobs"
SOCIAL_MEDIA_JOBS = "social_media_jobs"
FEEDBACK_JOBS = "feedback_jobs"
ANALYTICS_JOBS = "analytics_jobs"
ORCHESTRATOR_EVENTS = "orchestrator_events"

# Dead Letter Queues
DLQ_CONTENT_INTELLIGENCE = "dlq_content_intelligence"
DLQ_SOCIAL_MEDIA = "dlq_social_media"
DLQ_FEEDBACK = "dlq_feedback"
DLQ_ANALYTICS = "dlq_analytics"

# All queues list
ALL_QUEUES = [
    CONTENT_INTELLIGENCE_JOBS,
    SOCIAL_MEDIA_JOBS,
    FEEDBACK_JOBS,
    ANALYTICS_JOBS,
    ORCHESTRATOR_EVENTS,
    DLQ_CONTENT_INTELLIGENCE,
    DLQ_SOCIAL_MEDIA,
    DLQ_FEEDBACK,
    DLQ_ANALYTICS,
]
