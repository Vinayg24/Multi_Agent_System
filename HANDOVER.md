# HelloHospital AI Platform - Production Handover

## Overview

The HelloHospital AI Platform is a multi-agent AI automation platform designed for hospital content management. It integrates with various social media platforms (LinkedIn, Instagram, Facebook, Twitter) and Google Drive to automate content creation, approval workflows, and publishing.

## System Architecture

### Components

1. **Frontend (Next.js 14)**
   - Location: `frontend/`
   - Port: 3000
   - Framework: Next.js 14 with TypeScript
   - Styling: Tailwind CSS
   - UI Components: Radix UI

2. **Backend (FastAPI)**
   - Location: `backend/`
   - Port: 8000
   - Framework: FastAPI with Python 3.11
   - Database: PostgreSQL 15
   - Cache: Redis 7
   - Vector DB: ChromaDB

3. **Task Queue (Celery)**
   - Workers: 4 specialized queues
     - content_intelligence_jobs
     - social_media_jobs
     - feedback_jobs
     - analytics_jobs
   - Scheduler: Celery Beat

4. **Automation (n8n)**
   - Port: 5678
   - Auth: Basic Auth (admin/HelloN8n@123)

5. **Observability (Langfuse)**
   - Port: 3001
   - Purpose: LLM observability and tracing

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Node.js 18+ (for local development)
- Python 3.11+ (for local development)
- Git

### Docker Deployment (Recommended)

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd hellohospital-ai-platform
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your credentials (see API_CREDENTIALS_GUIDE.md)
   ```

3. **Start all services**
   ```bash
   cd docker
   docker-compose up -d
   ```

4. **Verify services are running**
   ```bash
   docker-compose ps
   ```

5. **Access the application**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Documentation: http://localhost:8000/docs
   - n8n: http://localhost:5678
   - Langfuse: http://localhost:3001

### Local Development

#### Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
python init_db.py
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

#### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

## Default Credentials

### Application Login
- Email: `admin@test.com`
- Password: `Admin@123456`

### n8n
- Username: `admin`
- Password: `HelloN8n@123`

### Database
- Database: `hellohospital`
- User: `hellohospital`
- Password: `hellohospital123`

## Configuration

### Environment Variables

Key environment variables in `.env`:

#### Database
```
POSTGRES_DB=hellohospital
POSTGRES_USER=hellohospital
POSTGRES_PASSWORD=hellohospital123
DATABASE_URL=postgresql+asyncpg://hellohospital:hellohospital123@postgres:5432/hellohospital
```

#### Redis
```
REDIS_CLUSTER_NODES=redis://redis:6379
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1
```

#### AI APIs
```
OPENAI_API_KEY=your-openai-api-key
ANTHROPIC_API_KEY=your-anthropic-api-key
GOOGLE_API_KEY=your-google-api-key
GROQ_API_KEY=your-groq-api-key
```

#### Social Media Platforms
```
LINKEDIN_CLIENT_ID=your-linkedin-client-id
LINKEDIN_CLIENT_SECRET=your-linkedin-client-secret
LINKEDIN_ACCESS_TOKEN=your-linkedin-access-token
LINKEDIN_ORGANIZATION_ID=your-linkedin-organization-id

INSTAGRAM_USER_ID=your-instagram-user-id
INSTAGRAM_ACCESS_TOKEN=your-instagram-access-token
INSTAGRAM_BUSINESS_ACCOUNT_ID=your-instagram-business-account-id

FACEBOOK_PAGE_ID=your-facebook-page-id
FACEBOOK_ACCESS_TOKEN=your-facebook-access-token
FACEBOOK_APP_ID=your-facebook-app-id
FACEBOOK_APP_SECRET=your-facebook-app-secret

TWITTER_API_KEY=your-twitter-api-key
TWITTER_API_SECRET=your-twitter-api-secret
TWITTER_ACCESS_TOKEN=your-twitter-access-token
TWITTER_ACCESS_TOKEN_SECRET=your-twitter-access-token-secret
TWITTER_BEARER_TOKEN=your-twitter-bearer-token

GOOGLE_DRIVE_CREDENTIALS=your-google-drive-credentials-json
GOOGLE_DRIVE_FOLDER_ID=your-google-drive-folder-id
```

## API Endpoints

### Authentication
- `POST /api/v1/auth/login` - Login and get JWT token

### Platform Management
- `GET /api/v1/platforms/credentials` - Get all platform credentials status
- `POST /api/v1/platforms/test/{platform}` - Test connection to a specific platform

### Content Management
- `GET /api/v1/posts` - List all posts
- `POST /api/v1/posts` - Create a new post
- `GET /api/v1/posts/{id}` - Get post details
- `PUT /api/v1/posts/{id}` - Update post
- `DELETE /api/v1/posts/{id}` - Delete post

### Webhooks
- `POST /api/v1/webhooks` - Handle webhook events

### Analytics
- `GET /api/v1/analytics` - Get analytics data

### Feedback
- `GET /api/v1/feedback` - List feedback
- `POST /api/v1/feedback` - Submit feedback

### Admin
- `GET /api/v1/admin/users` - List users
- `POST /api/v1/admin/users` - Create user

## Frontend Pages

- `/` - Redirects to login
- `/login` - Login page
- `/dashboard` - Main dashboard
- `/content/posts` - Content management
- `/content/posts/[id] - Post details
- `/approvals` - Approval workflow
- `/feedback` - Feedback management
- `/analytics` - Analytics dashboard
- `/settings` - Platform settings
- `/admin` - Admin panel

## Docker Services

### Service List

1. **postgres** - PostgreSQL database
2. **pgbouncer** - Database connection pooler
3. **redis** - Redis cache and message broker
4. **chromadb** - Vector database for embeddings
5. **fastapi** - Main backend API
6. **frontend** - Next.js frontend
7. **celery-content** - Content intelligence worker
8. **celery-social** - Social media publishing worker
9. **celery-feedback** - Feedback processing worker
10. **celery-analytics** - Analytics worker
11. **celery-beat** - Task scheduler
12. **n8n** - Workflow automation
13. **langfuse** - LLM observability

### Docker Commands

```bash
# Start all services
docker-compose up -d

# Stop all services
docker-compose down

# View logs
docker-compose logs -f

# Restart specific service
docker-compose restart fastapi

# Rebuild service
docker-compose up -d --build fastapi
```

## Troubleshooting

### Common Issues

1. **Frontend not loading**
   - Check if frontend container is running: `docker-compose ps frontend`
   - Check logs: `docker-compose logs frontend`
   - Verify NEXT_PUBLIC_API_URL is set correctly

2. **Backend API errors**
   - Check if backend container is running: `docker-compose ps fastapi`
   - Check logs: `docker-compose logs fastapi`
   - Verify database connection: `docker-compose exec fastapi python -c "from database.session import engine; print(engine.url)"`

3. **Celery workers not processing tasks**
   - Check worker status: `docker-compose ps celery-content`
   - Check Redis connection: `docker-compose exec redis redis-cli ping`
   - Verify broker URL in .env

4. **Database connection errors**
   - Check PostgreSQL health: `docker-compose exec postgres pg_isready`
   - Verify DATABASE_URL in .env
   - Check database logs: `docker-compose logs postgres`

### Health Checks

```bash
# Backend health
curl http://localhost:8000/health

# Frontend health
curl http://localhost:3000

# Redis health
docker-compose exec redis redis-cli ping

# PostgreSQL health
docker-compose exec postgres pg_isready
```

## Monitoring

### Logs

- Backend: `docker-compose logs -f fastapi`
- Frontend: `docker-compose logs -f frontend`
- Celery workers: `docker-compose logs -f celery-content celery-social celery-feedback celery-analytics`
- Database: `docker-compose logs -f postgres`

### Observability

- **Langfuse**: http://localhost:3001 - LLM call tracking and analytics
- **FastAPI Docs**: http://localhost:8000/docs - Interactive API documentation
- **n8n**: http://localhost:5678 - Workflow automation and monitoring

## Security Considerations

1. **Change default passwords** before production deployment
2. **Use HTTPS** in production
3. **Restrict CORS** origins in production
4. **Use strong JWT secrets** (minimum 32 characters)
5. **Enable rate limiting** for API endpoints
6. **Regularly update dependencies**
7. **Backup database** regularly
8. **Monitor logs** for suspicious activity

## Backup and Restore

### Database Backup

```bash
# Backup
docker-compose exec postgres pg_dump -U hellohospital hellohospital > backup.sql

# Restore
docker-compose exec -T postgres psql -U hellohospital hellohospital < backup.sql
```

### Volume Backup

```bash
# Backup volumes
docker run --rm -v hellohospital_postgres_data:/data -v $(pwd):/backup alpine tar czf /backup/postgres_backup.tar.gz /data
```

## Performance Optimization

1. **Database**: Use PgBouncer for connection pooling
2. **Redis**: Configure maxmemory and eviction policy
3. **Celery**: Adjust worker concurrency based on load
4. **Frontend**: Enable static asset caching
5. **API**: Implement response caching where appropriate

## Scaling

### Horizontal Scaling

```bash
# Scale Celery workers
docker-compose up -d --scale celery-content=3 --scale celery-social=3

# Scale FastAPI (behind load balancer)
docker-compose up -d --scale fastapi=3
```

## Support and Maintenance

### Regular Tasks

1. **Daily**: Monitor logs and error rates
2. **Weekly**: Review analytics and performance metrics
3. **Monthly**: Update dependencies and security patches
4. **Quarterly**: Review and optimize database performance

### Contact

For issues or questions, refer to the API_CREDENTIALS_GUIDE.md for platform-specific setup instructions.

## Version History

- **v1.0.0** - Initial production release
  - Fixed frontend styling issues
  - Added platform credential management
  - Implemented Docker containerization
  - Added platform test endpoints
  - Configured production-ready settings

## Notes

- The system uses JWT authentication with RS256 algorithm
- All social media integrations require valid API credentials
- The system supports multi-tenant architecture
- Content approval workflow is configurable
- AI model selection can be controlled via settings
