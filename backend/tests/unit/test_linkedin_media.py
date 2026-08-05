"""
Unit tests for LinkedIn Media Publishing capability.
"""
import os
import uuid
import pytest
from unittest.mock import AsyncMock, Mock, patch, mock_open
from datetime import datetime

import integrations.linkedin
from integrations.linkedin import _upload_media_to_linkedin, SimpleLinkedInPublisher, LinkedInPublisher
from services.n8n_publisher import N8NPublisher
from api.v1.posts import publish_direct

@pytest.fixture
def mock_db():
    db = AsyncMock()
    return db

@pytest.fixture
def mock_post():
    post = Mock()
    post.id = uuid.uuid4()
    post.tenant_id = uuid.uuid4()
    post.content = "Healthy choices for a better tomorrow."
    post.platform = Mock()
    post.platform.value = "linkedin"
    post.file_id = uuid.uuid4()
    return post

@pytest.fixture
def mock_file():
    file_rec = Mock()
    file_rec.id = uuid.uuid4()
    file_rec.drive_file_id = "drive-file-id-123"
    file_rec.file_name = "test_image.png"
    file_rec.file_type = "png"
    return file_rec

@pytest.mark.asyncio
@patch("httpx.AsyncClient")
async def test_upload_media_to_linkedin_success(mock_client_class):
    # Mock responses for registration, upload and polling
    mock_client = AsyncMock()
    mock_client_class.return_value.__aenter__.return_value = mock_client
    
    register_response = Mock()
    register_response.status_code = 200
    register_response.json.return_value = {
        "value": {
            "uploadMechanismSteps": [
                {
                    "uploadUrl": "https://linkedin.com/upload-here"
                }
            ],
            "asset": "urn:li:digitalmediaAsset:C5605AQG12345"
        }
    }
    
    upload_response = Mock()
    upload_response.status_code = 201
    
    poll_response = Mock()
    poll_response.status_code = 200
    poll_response.json.return_value = {
        "status": "AVAILABLE"
    }
    
    mock_client.post.return_value = register_response
    mock_client.put.return_value = upload_response
    mock_client.get.return_value = poll_response
    
    # Mock open file
    with patch("builtins.open", mock_open(read_data=b"dummy_bytes")), patch("os.path.exists", return_value=True):
        asset_urn, category = await _upload_media_to_linkedin(
            mock_client, {"Authorization": "Bearer token"}, "urn:li:organization:12345", "test_image.png"
        )
        
    assert asset_urn == "urn:li:digitalmediaAsset:C5605AQG12345"
    assert category == "IMAGE"


@pytest.mark.asyncio
@patch("httpx.AsyncClient")
async def test_simple_linkedin_publisher_with_media(mock_client_class):
    mock_client = AsyncMock()
    mock_client_class.return_value.__aenter__.return_value = mock_client
    
    publisher = SimpleLinkedInPublisher()
    publisher.access_token = "real-token"
    publisher.org_id = "org-123"
    
    post_response = Mock()
    post_response.status_code = 201
    post_response.headers = {"x-restli-id": "urn:li:share:112233"}
    mock_client.post.return_value = post_response
    
    flat_module = integrations.linkedin._linkedin_flat
    
    with patch.object(flat_module, "_upload_media_to_linkedin", AsyncMock(return_value=("urn:li:digitalmediaAsset:C123", "IMAGE"))), \
         patch("os.path.exists", return_value=True):
        res = await publisher.publish("Test post content", media_path="dummy_path.png")
        
    assert res["success"] is True
    assert res["platform_post_id"] == "urn:li:share:112233"
    mock_client.post.assert_called()


@pytest.mark.asyncio
@patch("httpx.AsyncClient")
async def test_linkedin_publisher_fallback_to_person(mock_client_class):
    mock_client = AsyncMock()
    mock_client_class.return_value.__aenter__.return_value = mock_client
    
    # First post (org post) fails with 403.
    # Second post (person post) succeeds.
    org_post_resp = Mock()
    org_post_resp.status_code = 403
    
    userinfo_resp = Mock()
    userinfo_resp.status_code = 200
    userinfo_resp.json.return_value = {"sub": "person-456"}
    
    person_post_resp = Mock()
    person_post_resp.status_code = 201
    person_post_resp.headers = {"x-restli-id": "urn:li:share:person-post"}
    
    mock_client.post.side_effect = [org_post_resp, person_post_resp]
    mock_client.get.return_value = userinfo_resp
    
    publisher = SimpleLinkedInPublisher()
    publisher.access_token = "real-token"
    publisher.org_id = "org-123"
    
    flat_module = integrations.linkedin._linkedin_flat
    
    with patch.object(flat_module, "_upload_media_to_linkedin", AsyncMock(return_value=("urn:li:digitalmediaAsset:C999", "IMAGE"))), \
         patch("os.path.exists", return_value=True):
        res = await publisher.publish("Test content", media_path="dummy_path.png")
        
    assert res["success"] is True
    assert res["platform_post_id"] == "urn:li:share:person-post"
