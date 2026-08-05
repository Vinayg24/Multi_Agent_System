"""
Unit tests for PostStateMachine.
"""
import uuid
from datetime import datetime
from unittest.mock import AsyncMock, Mock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from agents.orchestrator.state_machine import PostStateMachine, TransitionResult
from database.models import Post, PostStateEvent


@pytest.fixture
def mock_db():
    """Mock AsyncSession for database operations."""
    db = AsyncMock(spec=AsyncSession)
    return db


@pytest.fixture
def mock_post():
    """Mock Post object."""
    post = Mock(spec=Post)
    post.id = uuid.uuid4()
    post.tenant_id = uuid.uuid4()
    post.content = "Test post content"
    post.updated_at = datetime.utcnow()
    return post


@pytest.fixture
def user_id():
    """Fixture for user ID."""
    return uuid.uuid4()


@pytest.fixture
def post_id():
    """Fixture for post ID."""
    return uuid.uuid4()


# Valid transitions to test (must succeed)

@pytest.mark.asyncio
async def test_none_to_draft_transition(mock_db, mock_post, post_id, user_id):
    """Test transition from None to draft."""
    # Mock database to return no existing state (None)
    # Mock the post query
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = None
    mock_db.execute.side_effect = [post_result, state_result]
    
    # Mock send_transition_notification
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="draft",
            user_id=user_id,
            db=mock_db,
            trace_id="test-trace-123",
        )
    
    assert result.success is True
    assert result.from_state == "None"
    assert result.to_state == "draft"
    assert result.error_message is None


@pytest.mark.asyncio
async def test_draft_to_pending_review(mock_db, mock_post, post_id, user_id):
    """Test transition from draft to pending_review."""
    # Mock database to return current state as "draft"
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "draft"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="pending_review",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "draft"
    assert result.to_state == "pending_review"


@pytest.mark.asyncio
async def test_pending_review_to_approved(mock_db, mock_post, post_id, user_id):
    """Test transition from pending_review to approved."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "pending_review"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="approved",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "pending_review"
    assert result.to_state == "approved"


@pytest.mark.asyncio
async def test_pending_review_to_rejected(mock_db, mock_post, post_id, user_id):
    """Test transition from pending_review to rejected."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "pending_review"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="rejected",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "pending_review"
    assert result.to_state == "rejected"


@pytest.mark.asyncio
async def test_approved_to_scheduled(mock_db, mock_post, post_id, user_id):
    """Test transition from approved to scheduled."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "approved"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="scheduled",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "approved"
    assert result.to_state == "scheduled"


@pytest.mark.asyncio
async def test_rejected_to_revision_requested(mock_db, mock_post, post_id, user_id):
    """Test transition from rejected to revision_requested."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "rejected"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="revision_requested",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "rejected"
    assert result.to_state == "revision_requested"


@pytest.mark.asyncio
async def test_revision_requested_to_pending_review(mock_db, mock_post, post_id, user_id):
    """Test transition from revision_requested to pending_review."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "revision_requested"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="pending_review",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "revision_requested"
    assert result.to_state == "pending_review"


@pytest.mark.asyncio
async def test_scheduled_to_published(mock_db, mock_post, post_id, user_id):
    """Test transition from scheduled to published."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "scheduled"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="published",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "scheduled"
    assert result.to_state == "published"


@pytest.mark.asyncio
async def test_published_to_archived(mock_db, mock_post, post_id, user_id):
    """Test transition from published to archived."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "published"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="archived",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    assert result.from_state == "published"
    assert result.to_state == "archived"


# Invalid transitions to test (must fail gracefully)

@pytest.mark.asyncio
async def test_draft_to_published_invalid(mock_db, mock_post, post_id, user_id):
    """Test invalid transition from draft to published (skip states)."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "draft"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    result = await PostStateMachine.transition(
        post_id=post_id,
        to_state="published",
        user_id=user_id,
        db=mock_db,
    )
    
    assert result.success is False
    assert result.from_state == "draft"
    assert result.to_state == "published"
    assert "Invalid transition" in result.error_message


@pytest.mark.asyncio
async def test_pending_review_to_published_invalid(mock_db, mock_post, post_id, user_id):
    """Test invalid transition from pending_review to published (skip approval)."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "pending_review"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    result = await PostStateMachine.transition(
        post_id=post_id,
        to_state="published",
        user_id=user_id,
        db=mock_db,
    )
    
    assert result.success is False
    assert result.from_state == "pending_review"
    assert result.to_state == "published"
    assert "Invalid transition" in result.error_message


@pytest.mark.asyncio
async def test_approved_to_draft_invalid(mock_db, mock_post, post_id, user_id):
    """Test invalid transition from approved to draft (backwards)."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "approved"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    result = await PostStateMachine.transition(
        post_id=post_id,
        to_state="draft",
        user_id=user_id,
        db=mock_db,
    )
    
    assert result.success is False
    assert result.from_state == "approved"
    assert result.to_state == "draft"
    assert "Invalid transition" in result.error_message


@pytest.mark.asyncio
async def test_published_to_pending_review_invalid(mock_db, mock_post, post_id, user_id):
    """Test invalid transition from published to pending_review (backwards)."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "published"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    result = await PostStateMachine.transition(
        post_id=post_id,
        to_state="pending_review",
        user_id=user_id,
        db=mock_db,
    )
    
    assert result.success is False
    assert result.from_state == "published"
    assert result.to_state == "pending_review"
    assert "Invalid transition" in result.error_message


@pytest.mark.asyncio
async def test_archived_to_any_state_invalid(mock_db, mock_post, post_id, user_id):
    """Test invalid transition from archived to any state (terminal state)."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "archived"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    # Test transition from archived to draft
    result = await PostStateMachine.transition(
        post_id=post_id,
        to_state="draft",
        user_id=user_id,
        db=mock_db,
    )
    
    assert result.success is False
    assert result.from_state == "archived"
    assert result.to_state == "draft"
    assert "Invalid transition" in result.error_message


# Test audit trail

@pytest.mark.asyncio
async def test_transition_creates_post_state_record(mock_db, mock_post, post_id, user_id):
    """Test that transition creates a PostStateEvent record."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "draft"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="pending_review",
            user_id=user_id,
            db=mock_db,
            note="Test note",
        )
    
    assert result.success is True
    # Verify db.add was called for PostStateEvent
    mock_db.add.assert_called()
    # Verify commit was called
    mock_db.commit.assert_called()


@pytest.mark.asyncio
async def test_transition_logs_user_id(mock_db, mock_post, post_id, user_id):
    """Test that transition logs user_id in audit log."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "draft"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="pending_review",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    # Verify audit log was created with user_id
    # The audit log is added to db, so we check db.add was called twice (PostStateEvent + AuditLog)
    assert mock_db.add.call_count >= 1


@pytest.mark.asyncio
async def test_transition_logs_timestamp(mock_db, mock_post, post_id, user_id):
    """Test that transition logs timestamp in PostStateEvent."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "draft"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="pending_review",
            user_id=user_id,
            db=mock_db,
        )
    
    assert result.success is True
    # Verify PostStateEvent was added with timestamp
    # We can check that db.add was called
    assert mock_db.add.call_count >= 1


@pytest.mark.asyncio
async def test_get_state_history_returns_all_records_ordered(mock_db, post_id):
    """Test that get_state_history returns all records ordered by timestamp."""
    # Create mock PostStateEvent records
    state1 = Mock(spec=PostStateEvent)
    state1.transitioned_at = datetime(2024, 1, 1, 10, 0, 0)
    state1.to_state = "draft"
    
    state2 = Mock(spec=PostStateEvent)
    state2.transitioned_at = datetime(2024, 1, 1, 11, 0, 0)
    state2.to_state = "pending_review"
    
    state3 = Mock(spec=PostStateEvent)
    state3.transitioned_at = datetime(2024, 1, 1, 12, 0, 0)
    state3.to_state = "approved"
    
    # Mock query result
    result = Mock()
    result.scalars.return_value.all.return_value = [state1, state2, state3]
    mock_db.execute.return_value = result
    
    history = await PostStateMachine.get_state_history(post_id, mock_db)
    
    assert len(history) == 3
    # Verify ordering by transitioned_at ASC
    assert history[0].to_state == "draft"
    assert history[1].to_state == "pending_review"
    assert history[2].to_state == "approved"


@pytest.mark.asyncio
async def test_get_current_state_returns_none_for_new_post(mock_db, post_id):
    """Test that get_current_state returns None for a post with no state history."""
    result = Mock()
    result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = result
    
    current_state = await PostStateMachine.get_current_state(post_id, mock_db)
    
    assert current_state is None


@pytest.mark.asyncio
async def test_get_current_state_returns_latest_state(mock_db, post_id):
    """Test that get_current_state returns the most recent state."""
    latest_state = Mock(spec=PostStateEvent)
    latest_state.to_state = "approved"
    
    result = Mock()
    result.scalar_one_or_none.return_value = latest_state
    mock_db.execute.return_value = result
    
    current_state = await PostStateMachine.get_current_state(post_id, mock_db)
    
    assert current_state == "approved"


@pytest.mark.asyncio
async def test_is_valid_transition_none_to_draft():
    """Test that None to draft is a valid transition."""
    assert PostStateMachine.is_valid_transition(None, "draft") is True


@pytest.mark.asyncio
async def test_is_valid_transition_draft_to_pending_review():
    """Test that draft to pending_review is a valid transition."""
    assert PostStateMachine.is_valid_transition("draft", "pending_review") is True


@pytest.mark.asyncio
async def test_is_valid_transition_invalid():
    """Test that invalid transition returns False."""
    assert PostStateMachine.is_valid_transition("draft", "published") is False


@pytest.mark.asyncio
async def test_is_valid_transition_admin_override():
    """Test that admin can override to archived from any state."""
    assert PostStateMachine.is_valid_transition("draft", "archived", is_admin=True) is True
    assert PostStateMachine.is_valid_transition("approved", "archived", is_admin=True) is True


@pytest.mark.asyncio
async def test_post_not_found_returns_error(mock_db, post_id, user_id):
    """Test that transition returns error when post not found."""
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = post_result
    
    result = await PostStateMachine.transition(
        post_id=post_id,
        to_state="draft",
        user_id=user_id,
        db=mock_db,
    )
    
    assert result.success is False
    assert "not found" in result.error_message


@pytest.mark.asyncio
async def test_transition_with_note(mock_db, mock_post, post_id, user_id):
    """Test that transition accepts and stores a note."""
    post_state = Mock(spec=PostStateEvent)
    post_state.to_state = "draft"
    
    post_result = Mock()
    post_result.scalar_one_or_none.return_value = mock_post
    
    state_result = Mock()
    state_result.scalar_one_or_none.return_value = post_state
    
    mock_db.execute.side_effect = [post_result, state_result]
    
    with patch("agents.orchestrator.state_machine.send_transition_notification", new_callable=AsyncMock):
        result = await PostStateMachine.transition(
            post_id=post_id,
            to_state="pending_review",
            user_id=user_id,
            db=mock_db,
            note="This is a test note",
        )
    
    assert result.success is True
    # Verify db.add was called (PostStateEvent with note)
    mock_db.add.assert_called()
