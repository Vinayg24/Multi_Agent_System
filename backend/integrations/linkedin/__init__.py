# LinkedIn integration sub-package
#
# NOTE: integrations/linkedin.py (flat module) is shadowed by this directory on
# Python's import system. We use importlib to load the flat file explicitly and
# re-export the classes that consumers expect via `from integrations.linkedin import ...`

import importlib.util
import os as _os

_flat_linkedin_path = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), "linkedin.py")
_spec = importlib.util.spec_from_file_location("integrations._linkedin_flat", _flat_linkedin_path)
_linkedin_flat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_linkedin_flat)

# Re-export the public API from the flat module
LinkedInPublisher = _linkedin_flat.LinkedInPublisher
SimpleLinkedInPublisher = _linkedin_flat.SimpleLinkedInPublisher
linkedin_publisher = _linkedin_flat.linkedin_publisher
PublishResult = _linkedin_flat.PublishResult
CircuitBreaker = _linkedin_flat.CircuitBreaker
RateLimitError = _linkedin_flat.RateLimitError
AuthExpiredError = _linkedin_flat.AuthExpiredError
_upload_media_to_linkedin = _linkedin_flat._upload_media_to_linkedin

__all__ = [
    "LinkedInPublisher",
    "SimpleLinkedInPublisher",
    "linkedin_publisher",
    "PublishResult",
    "CircuitBreaker",
    "RateLimitError",
    "AuthExpiredError",
    "_upload_media_to_linkedin",
]
