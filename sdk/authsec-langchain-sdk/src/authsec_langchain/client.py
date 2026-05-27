"""AuthsecClient: thin HTTP wrapper around the AuthSec REST surface.

The client exposes only the endpoints an agent SDK needs:

  - Delegation-token fetch (GET /authsec/uflow/sdk/delegation-token)
  - Cloud credential exchange (POST /authsec/spire/oidc/exchange/{aws,azure,gcp})
  - CIBA initiate + poll (POST /authsec/uflow/auth/ciba/{initiate,token})

It deliberately does NOT cover admin endpoints, tenant CRUD, RBAC management,
SAML, or anything else outside the agent's runtime path. Keep the surface
small; add only when an agent integration actually needs it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Optional

import httpx

from authsec_langchain.errors import (
    CIBADeniedError,
    CIBATimeoutError,
    DelegationError,
)

CloudProvider = Literal["aws", "azure", "gcp"]


@dataclass(frozen=True)
class AuthsecConfig:
    """Configuration for the AuthSec client.

    Attributes:
        base_url: AuthSec server root, e.g. "https://auth.example.com" or
                  "http://localhost:7468". The "/authsec" path prefix is
                  appended by the client.
        client_id: The agent's client_id (UUID) registered in AuthSec.
                   For /sdk/delegation-token this IS the identity — the
                   endpoint is unauthenticated and looks up the agent by
                   client_id alone.
        api_token: Optional bootstrap JWT for endpoints that DO require
                   auth (e.g. admin endpoints if you use the SDK for them).
                   Not needed for delegation-token or cloud exchange.
        tenant_id: Optional, for CIBA endpoint selection.
        timeout: Per-request timeout in seconds.
        ciba_poll_interval: Seconds between CIBA poll attempts.
        ciba_poll_timeout: Max total seconds to wait for CIBA approval.
    """

    base_url: str
    client_id: str
    api_token: Optional[str] = None
    tenant_id: Optional[str] = None
    timeout: float = 10.0
    ciba_poll_interval: float = 2.0
    ciba_poll_timeout: float = 120.0


class AuthsecClient:
    """Synchronous client. For async use httpx directly via _http()."""

    def __init__(self, config: AuthsecConfig):
        self.config = config
        headers = {"User-Agent": "authsec-langchain/0.1"}
        if config.api_token:
            headers["Authorization"] = f"Bearer {config.api_token}"
        self._client = httpx.Client(
            base_url=config.base_url.rstrip("/"),
            timeout=config.timeout,
            headers=headers,
        )
        self._cached_delegation_token: Optional[str] = None
        self._cached_delegation_expires: float = 0.0

    # ── Delegation token ──────────────────────────────────────────────

    def get_delegation_token(self, *, force_refresh: bool = False) -> str:
        """Return a current delegation JWT for this agent.

        Calls GET /authsec/uflow/sdk/delegation-token?client_id=<id>.
        Cached in-memory with a 60-second safety margin before expiry.

        Raises DelegationError on:
          - 400 (client_id missing/malformed)
          - 404 (no active token — admin must call /delegate-token first)
          - 410 (token expired — admin must re-delegate)
          - other non-200 responses
        """
        now = time.time()
        if (
            not force_refresh
            and self._cached_delegation_token
            and self._cached_delegation_expires - 60 > now
        ):
            return self._cached_delegation_token

        resp = self._client.get(
            "/authsec/uflow/sdk/delegation-token",
            params={"client_id": self.config.client_id},
        )
        if resp.status_code != 200:
            raise DelegationError(
                f"delegation-token fetch failed: {resp.status_code} {resp.text}"
            )
        payload = resp.json()
        token = payload.get("token") or payload.get("access_token")
        if not token:
            raise DelegationError(f"delegation-token response missing token: {payload}")

        # AuthSec returns expires_at as ISO-8601 (e.g. "2026-05-20T07:25:36.866214Z").
        # Fall back to ttl_seconds or expires_in if expires_at is missing.
        expires_at_str = payload.get("expires_at")
        if expires_at_str:
            try:
                expiry = datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
                self._cached_delegation_expires = expiry.timestamp()
            except ValueError:
                self._cached_delegation_expires = now + int(payload.get("ttl_seconds", 3600))
        else:
            self._cached_delegation_expires = now + int(
                payload.get("ttl_seconds", payload.get("expires_in", 3600))
            )

        self._cached_delegation_token = token
        return token

    # ── Cloud credential exchange ────────────────────────────────────

    def exchange_cloud_credentials(
        self,
        provider: CloudProvider,
        *,
        audience: str,
        role_arn: Optional[str] = None,
        resource_id: Optional[str] = None,
        service_email: Optional[str] = None,
        scope: Optional[str] = None,
    ) -> dict[str, Any]:
        """Exchange the agent's identity for cloud-native credentials.

        Calls POST /authsec/spire/oidc/exchange/{provider}. Returns the
        provider-specific response (STS for AWS, AAD for Azure, IAM-SA for GCP).
        """
        body: dict[str, Any] = {"provider": provider, "audience": audience}
        if role_arn:
            body["role_arn"] = role_arn
        if resource_id:
            body["resource_id"] = resource_id
        if service_email:
            body["service_email"] = service_email
        if scope:
            body["scope"] = scope

        resp = self._client.post(
            f"/authsec/spire/oidc/exchange/{provider}", json=body
        )
        if resp.status_code != 200:
            raise DelegationError(
                f"cloud exchange ({provider}) failed: {resp.status_code} {resp.text}"
            )
        return resp.json()

    # ── CIBA (human-in-the-loop approval) ─────────────────────────────

    def request_approval(
        self,
        *,
        login_hint: str,
        scope: str = "openid",
        binding_message: Optional[str] = None,
        requested_expiry: Optional[int] = None,
    ) -> str:
        """Initiate a CIBA approval flow and block until the user responds.

        Returns the resulting JWT on approval. Raises CIBADeniedError on
        denial or CIBATimeoutError if the polling window elapses.

        The tenant-scoped endpoints are used when tenant_id is configured;
        otherwise the user-level CIBA endpoints.
        """
        prefix = (
            "/authsec/uflow/tenantAuth/ciba"
            if self.config.tenant_id
            else "/authsec/uflow/auth/ciba"
        )

        init_body: dict[str, Any] = {"login_hint": login_hint, "scope": scope}
        if binding_message:
            init_body["binding_message"] = binding_message
        if requested_expiry:
            init_body["requested_expiry"] = requested_expiry

        init_resp = self._client.post(f"{prefix}/initiate", json=init_body)
        if init_resp.status_code != 200:
            raise DelegationError(
                f"CIBA initiate failed: {init_resp.status_code} {init_resp.text}"
            )
        auth_req_id = init_resp.json().get("auth_req_id")
        if not auth_req_id:
            raise DelegationError(f"CIBA initiate missing auth_req_id: {init_resp.json()}")

        return self._poll_ciba(prefix, auth_req_id)

    def _poll_ciba(self, prefix: str, auth_req_id: str) -> str:
        deadline = time.time() + self.config.ciba_poll_timeout
        while time.time() < deadline:
            resp = self._client.post(
                f"{prefix}/token", json={"auth_req_id": auth_req_id}
            )
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("access_token"):
                return data["access_token"]

            error = data.get("error")
            if error == "authorization_pending" or error == "slow_down":
                time.sleep(self.config.ciba_poll_interval)
                continue
            if error == "access_denied":
                raise CIBADeniedError("User denied the approval request")
            if error == "expired_token":
                raise CIBATimeoutError("CIBA request expired before user responded")

            # Unknown non-200 → fail fast rather than poll forever.
            raise DelegationError(
                f"CIBA token poll failed: {resp.status_code} {resp.text}"
            )

        raise CIBATimeoutError(
            f"CIBA approval not received within {self.config.ciba_poll_timeout}s"
        )

    # ── Low-level escape hatch ────────────────────────────────────────

    def _http(self) -> httpx.Client:
        """Expose the underlying httpx.Client for advanced callers.

        Use this only when you need an endpoint the SDK doesn't wrap yet,
        and consider opening a PR to wrap it properly.
        """
        return self._client

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "AuthsecClient":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()
