# HelloHospital AI Platform

A multi-agent AI platform for healthcare social media content intelligence, featuring automated content processing, PHI detection, sentiment analysis, and multi-platform social media generation.

## Architecture Overview

The platform is built as a multi-tenant, event-driven system with the following components:

- **FastAPI Backend**: RESTful API with async SQLAlchemy ORM
- **Celery Workers**: Distributed task processing with Redis Cluster
- **PostgreSQL**: Multi-tenant database with Alembic migrations
- **ChromaDB**: Tenant-isolated vector embeddings for content search
- **Redis Cluster**: Caching, task queues, and semantic cache
- **n8n**: Workflow automation and integration hub
- **Langfuse**: LLM observability and cost tracking

## Agents

### Content Intelligence Agent
- Parses PDF, DOCX, Excel, CSV, Audio, Image, and TXT files
- PHI detection using Microsoft Presidio with quarantine on detection
- Topic tag extraction using GPT-4o-mini
- Content embedding with OpenAI text-embedding-3-small
- Tenant-isolated ChromaDB collections

### Social Media Agent
- Generates content for LinkedIn, Instagram, Facebook, and Twitter
- AI-powered content generation with GPT-4.1, Claude Sonnet 4.5, and Gemini 1.5 Flash fallback
- Semantic caching with Redis
- Cost tracking and monthly caps
- Platform-specific best practices for posting times

### Feedback Agent
- Sentiment analysis using GPT-4o-mini
- Topic extraction and summarization
- Escalation logic for negative feedback

### Analytics Agent
- Engagement metrics aggregation
- AI-powered recommendations
- Platform performance analysis

### Orchestrator
- Event routing between agents
- Job lifecycle management
- Dead letter queue handling

## Quick Start

### Prerequisites
- Docker and Docker Compose
- Python 3.11+
- PostgreSQL 15+
- Redis 7+

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd hellohospital-ai-platform
```

2. Copy environment variables:
```bash
cp .env.example .env
```

3. Edit `.env` with your API keys and configuration:
```bash
# Required API keys
OPENAI_API_KEY=sk-your-openai-api-key
ANTHROPIC_API_KEY=sk-your-anthropic-api-key
GOOGLE_API_KEY=your-google-api-key

# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/hellohospital
```

4. Start services with Docker Compose:
```bash
cd docker
docker-compose up -d
```

5. Run database migrations:
```bash
cd ../backend
alembic upgrade head
```

6. Seed initial data:
```bash
python seed.py
```

7. Start the FastAPI backend:
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

8. Start Celery workers:
```bash
celery -A queues.celery_app worker -l info -Q content_intelligence_jobs,social_media_jobs,feedback_jobs,analytics_jobs,orchestrator_events
celery -A queues.celery_app beat -l info
```

## API Endpoints

### Webhooks
- `POST /api/v1/webhooks/drive-upload` - Handle Google Drive file uploads
- `POST /api/v1/webhooks/feedback` - Handle feedback submissions

### Posts
- `GET /api/v1/posts/` - List posts with filters
- `GET /api/v1/posts/{post_id}` - Get specific post
- `PATCH /api/v1/posts/{post_id}` - Update post
- `DELETE /api/v1/posts/{post_id}` - Delete post
- `GET /api/v1/posts/{post_id}/history` - Get post state history

### Feedback
- `POST /api/v1/feedback/` - Create feedback
- `GET /api/v1/feedback/` - List feedback
- `GET /api/v1/feedback/{feedback_id}` - Get specific feedback
- `GET /api/v1/feedback/summary/tenant/{tenant_id}` - Get feedback summary

### Analytics
- `GET /api/v1/analytics/dashboard/{tenant_id}` - Get dashboard analytics
- `GET /api/v1/analytics/recommendations/{tenant_id}` - Get AI recommendations
- `GET /api/v1/analytics/engagement/timeline/{tenant_id}` - Get engagement timeline

### Admin
- `GET /api/v1/admin/tenants` - List tenants
- `GET /api/v1/admin/users` - List users
- `GET /api/v1/admin/jobs` - List jobs
- `GET /api/v1/admin/costs/{tenant_id}` - Get cost summary
- `GET /api/v1/admin/phi-events` - List PHI events
- `GET /api/v1/admin/audit-logs` - List audit logs
- `GET /api/v1/admin/system/health` - System health check

## File Parsers

The platform supports the following file types:

- **PDF**: Text extraction with PyMuPDF, OCR for scanned PDFs using Gemini Flash
- **DOCX**: Paragraph, heading, and table extraction with python-docx
- **Excel/CSV**: Data extraction and summarization with openpyxl and pandas
- **Audio**: Transcription with Gemini Flash
- **Image**: Description with Gemini Flash vision
- **TXT**: Direct text extraction

## PHI Detection

PHI (Protected Health Information) detection uses Microsoft Presidio:
- Detects names, dates, medical record numbers, addresses, etc.
- Configurable confidence threshold
- Automatic quarantine on detection
- Alert notifications via webhook

## Cost Tracking

The platform tracks LLM usage costs:
- Per-tenant monthly cost caps
- Agent-level cost breakdown
- Token usage tracking
- Cached vs. non-cached cost differentiation

## Multi-Tenancy

- Tenant isolation at database level
- Tenant-specific ChromaDB collections
- Per-tenant configuration and limits
- Audit logging per tenant

## Monitoring

- Structured JSON logging with trace context
- Langfuse integration for LLM observability
- Cost tracking and alerts
- System health endpoints

## Development

### Running Tests
```bash
pytest tests/
```

### Code Structure
```
backend/
├── agents/
│   ├── content_intelligence_agent/
│   ├── social_media_agent/
│   ├── feedback_agent/
│   ├── analytics_agent/
│   └── orchestrator/
├── api/v1/
├── config/
├── database/
├── ingestion/
├── observability/
├── queues/
└── ai/prompts/
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Write tests
5. Submit a pull request

## License

Proprietary - HelloHospital AI Platform

## Support

For support, contact dev@hellohospital.com
