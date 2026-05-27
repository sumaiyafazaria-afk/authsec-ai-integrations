"""Exception hierarchy for the AuthSec LangChain SDK.

All SDK errors derive from AuthsecError so callers can do a single
`except AuthsecError` and still distinguish failure modes via subclasses.
"""

from __future__ import annotations


class AuthsecError(Exception):
    """Base class for every error raised by this SDK."""


class DelegationError(AuthsecError):
    """A delegation-token call failed (policy missing, expired, revoked, etc.)."""


class CIBARequiredError(AuthsecError):
    """The agent attempted an action that requires human approval.

    The SDK raises this when a high-risk tool call returns a 401/403 with a
    `ciba_required` hint, or when the caller explicitly requests approval via
    AuthsecClient.require_approval().
    """

    def __init__(self, message: str, auth_req_id: str | None = None):
        super().__init__(message)
        self.auth_req_id = auth_req_id


class CIBADeniedError(AuthsecError):
    """The user explicitly denied the approval request."""


class CIBATimeoutError(AuthsecError):
    """The user did not respond within the configured polling window."""
