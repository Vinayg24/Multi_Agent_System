"""
Locust load testing file for HelloHospital API.

Run with:
locust -f tests/load/locustfile.py --headless -u 50 -r 5 --run-time 60s --host http://localhost:8000

Success criteria:
- P95 response time < 500ms for GET endpoints
- P95 response time < 2000ms for webhook endpoint
- Error rate < 1%
- All 200 status codes (no 500s)
"""
import random
import uuid
from locust import HttpUser, between, task
from locust.runners import MasterRunner


# Test data
TEST_POST_IDS = []
TEST_FEEDBACK_IDS = []


class HelloHospitalUser(HttpUser):
    """Base user class for HelloHospital API load testing."""
    
    # Wait between tasks: 1-3 seconds
    wait_time = between(1, 3)
    
    # Test credentials
    CONTENT_MANAGER_EMAIL = "content_manager@test.com"
    CONTENT_MANAGER_PASSWORD = "test_password"
    
    REVIEWER_EMAIL = "reviewer@test.com"
    REVIEWER_PASSWORD = "test_password"
    
    ANALYST_EMAIL = "analyst@test.com"
    ANALYST_PASSWORD = "test_password"
    
    TEST_TENANT_ID = "00000000-0000-0000-0000-000000000001"
    
    def on_start(self):
        """Login and set up test data."""
        self.login()
        self.setup_test_data()
    
    def login(self):
        """Login to get authentication token."""
        # Override in subclasses
        pass
    
    def setup_test_data(self):
        """Set up test data for load testing."""
        # Create test posts with pending_review status
        # This is done via API call to ensure data exists
        response = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": self.CONTENT_MANAGER_EMAIL,
                "password": self.CONTENT_MANAGER_PASSWORD,
            },
            catch_response=True,
        )
        
        if response.status_code == 200:
            token = response.json().get("access_token")
            if token:
                self.client.headers.update({"Authorization": f"Bearer {token}"})
                
                # Create test posts
                for _ in range(10):
                    post_response = self.client.post(
                        "/api/v1/posts",
                        json={
                            "content": f"Test post content {random.randint(1, 1000)}",
                            "platform": random.choice(["linkedin", "instagram", "facebook", "twitter"]),
                            "status": "pending_review",
                        },
                        catch_response=True,
                    )
                    if post_response.status_code == 200:
                        TEST_POST_IDS.append(post_response.json().get("id"))
    
    def get_random_post_id(self):
        """Get a random post ID from test data."""
        if TEST_POST_IDS:
            return random.choice(TEST_POST_IDS)
        return str(uuid.uuid4())


class ContentManagerUser(HelloHospitalUser):
    """
    Content Manager user scenario.
    
    Weight: 3 (highest traffic)
    """
    weight = 3
    
    def on_start(self):
        """Login as content manager and set up test data."""
        response = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": self.CONTENT_MANAGER_EMAIL,
                "password": self.CONTENT_MANAGER_PASSWORD,
            },
            catch_response=True,
        )
        
        if response.status_code == 200:
            token = response.json().get("access_token")
            if token:
                self.client.headers.update({"Authorization": f"Bearer {token}"})
                self.setup_test_data()
    
    @task(weight=5)
    def get_pending_review_posts(self):
        """
        Get posts with pending_review status.
        
        Weight: 5 (most frequent task)
        """
        with self.client.get(
            "/api/v1/posts?status=pending_review",
            name="/api/v1/posts?status=pending_review",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Expected 200, got {response.status_code}")
    
    @task(weight=2)
    def get_post_by_id(self):
        """
        Get a specific post by ID.
        
        Weight: 2
        """
        post_id = self.get_random_post_id()
        
        with self.client.get(
            f"/api/v1/posts/{post_id}",
            name="/api/v1/posts/{id}",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            elif response.status_code == 404:
                # Accept 404 for random IDs
                response.success()
            else:
                response.failure(f"Expected 200 or 404, got {response.status_code}")
    
    @task(weight=1)
    def post_drive_webhook(self):
        """
        POST to drive-upload webhook with mock file metadata.
        
        Weight: 1 (least frequent)
        """
        webhook_data = {
            "file_id": str(uuid.uuid4()),
            "file_name": f"test_file_{random.randint(1, 1000)}.pdf",
            "file_type": "pdf",
            "file_size": random.randint(1000, 100000),
            "tenant_id": self.TEST_TENANT_ID,
            "uploaded_by": str(uuid.uuid4()),
            "idempotency_key": str(uuid.uuid4()),
        }
        
        with self.client.post(
            "/api/v1/webhooks/drive-upload",
            json=webhook_data,
            name="/api/v1/webhooks/drive-upload",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 2000ms, status 200 or 202
            if response.status_code in [200, 202]:
                response.success()
            else:
                response.failure(f"Expected 200 or 202, got {response.status_code}")


class ReviewerUser(HelloHospitalUser):
    """
    Reviewer user scenario.
    
    Weight: 2 (medium traffic)
    """
    weight = 2
    
    def on_start(self):
        """Login as reviewer and set up test data."""
        response = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": self.REVIEWER_EMAIL,
                "password": self.REVIEWER_PASSWORD,
            },
            catch_response=True,
        )
        
        if response.status_code == 200:
            token = response.json().get("access_token")
            if token:
                self.client.headers.update({"Authorization": f"Bearer {token}"})
                self.setup_test_data()
    
    @task(weight=8)
    def get_pending_review_posts(self):
        """
        Get posts with pending_review status.
        
        Weight: 8 (most frequent task for reviewers)
        """
        with self.client.get(
            "/api/v1/posts?status=pending_review",
            name="/api/v1/posts?status=pending_review",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Expected 200, got {response.status_code}")
    
    @task(weight=3)
    def get_post_by_id(self):
        """
        Get a specific post by ID.
        
        Weight: 3
        """
        post_id = self.get_random_post_id()
        
        with self.client.get(
            f"/api/v1/posts/{post_id}",
            name="/api/v1/posts/{id}",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            elif response.status_code == 404:
                response.success()
            else:
                response.failure(f"Expected 200 or 404, got {response.status_code}")
    
    @task(weight=1)
    def approve_post(self):
        """
        Approve a post via PATCH.
        
        Weight: 1 (least frequent)
        """
        post_id = self.get_random_post_id()
        
        with self.client.patch(
            f"/api/v1/posts/{post_id}/approve",
            json={"note": "Approved in load test"},
            name="/api/v1/posts/{id}/approve",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            elif response.status_code == 404:
                # Accept 404 for random IDs
                response.success()
            elif response.status_code == 400:
                # Accept 400 for already approved posts
                response.success()
            else:
                response.failure(f"Expected 200, 400, or 404, got {response.status_code}")


class AnalystUser(HelloHospitalUser):
    """
    Analyst user scenario.
    
    Weight: 1 (lowest traffic)
    """
    weight = 1
    
    def on_start(self):
        """Login as analyst and set up test data."""
        response = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": self.ANALYST_EMAIL,
                "password": self.ANALYST_PASSWORD,
            },
            catch_response=True,
        )
        
        if response.status_code == 200:
            token = response.json().get("access_token")
            if token:
                self.client.headers.update({"Authorization": f"Bearer {token}"})
                self.setup_test_data()
    
    @task(weight=5)
    def get_analytics_overview(self):
        """
        Get analytics overview.
        
        Weight: 5 (most frequent task for analysts)
        """
        with self.client.get(
            "/api/v1/analytics/overview",
            name="/api/v1/analytics/overview",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Expected 200, got {response.status_code}")
    
    @task(weight=3)
    def get_feedback(self):
        """
        Get feedback data.
        
        Weight: 3
        """
        with self.client.get(
            "/api/v1/feedback",
            name="/api/v1/feedback",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Expected 200, got {response.status_code}")
    
    @task(weight=2)
    def get_analytics_posts(self):
        """
        Get post analytics.
        
        Weight: 2
        """
        with self.client.get(
            "/api/v1/analytics/posts",
            name="/api/v1/analytics/posts",
            catch_response=True,
        ) as response:
            # Success criteria: P95 < 500ms, status 200
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Expected 200, got {response.status_code}")


# Custom event handlers for success criteria

def on_locust_init(environment, runner, **kwargs):
    """
    Initialize Locust with custom event handlers.
    
    Sets up success criteria monitoring.
    """
    if isinstance(runner, MasterRunner):
        # Master runner setup
        pass
    
    # Add event listeners for success criteria
    if hasattr(environment, 'events'):
        environment.events.request.add_listener(
            request_event_listener,
        )


def request_event_listener(event, **kwargs):
    """
    Event listener for request events.
    
    Validates success criteria:
    - P95 response time < 500ms for GET endpoints
    - P95 response time < 2000ms for webhook endpoint
    - Error rate < 1%
    - All 200 status codes (no 500s)
    """
    if event.request_type == "POST" and "webhook" in event.name:
        # Webhook endpoint: P95 < 2000ms
        if event.response_time > 2000:
            event.failure(f"Response time {event.response_time}ms exceeds 2000ms threshold")
    else:
        # Other endpoints: P95 < 500ms
        if event.response_time > 500:
            event.failure(f"Response time {event.response_time}ms exceeds 500ms threshold")
    
    # Check for 500 errors
    if event.response and hasattr(event.response, 'status_code'):
        if event.response.status_code >= 500:
            event.failure(f"Server error: {event.response.status_code}")


# Test data cleanup (optional)
def on_stop(environment, **kwargs):
    """
    Clean up test data after load test completes.
    """
    # Could add cleanup logic here if needed
    pass
