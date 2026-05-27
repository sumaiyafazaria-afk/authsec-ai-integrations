"""
authsec_helper.py — AuthSec framework-agnostic wrapper (LlamaIndex Integration)

This module wraps the official `authsec-langchain-sdk` to provide delegation
token retrieval for the LlamaIndex framework. The SDK handles the exact request
contract (headers, metadata) expected by the AuthSec backend for Trust
Delegation target type "Langchain AI agent".

Architecture:
    LlamaIndex Reader (custom_reader.py)
      └── AuthSecClient (this module) ← thin wrapper
            └── AuthsecClient (authsec-langchain-sdk) ← LIVE path
                  └── GET /authsec/uflow/sdk/delegation-token?client_id=<id>

Mock fallback is preserved: if the SDK call fails or env vars are missing,
the wrapper generates a local mock JWT token for zero-setup demos.
"""

import os
import sys
import time
import json
import base64
from typing import Dict, Any, Optional

# Ensure UTF-8 output on Windows terminals (prevents UnicodeEncodeError on cp1252)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


class AuthSecClient:
    """
    Framework-agnostic AuthSec client wrapper for the LlamaIndex integration.

    Internally delegates to the official `authsec-langchain-sdk` for LIVE mode.
    Automatically falls back to MOCK mode when env vars are absent or the SDK
    call fails (e.g., AuthSec server not reachable, 404 client not found).

    Usage:
        client = AuthSecClient()
        token  = client.get_delegation_token()
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        client_id: Optional[str] = None,
    ):
        self.base_url  = base_url  or os.getenv("AUTHSEC_BASE_URL")
        self.client_id = client_id or os.getenv("AUTHSEC_AGENT_CLIENT_ID")

        # LIVE mode requires both base_url and client_id
        self.mock_mode    = not (self.base_url and self.client_id)
        self._sdk_client  = None  # initialized below in LIVE mode

        print("\n[AuthSec SDK] -- Initializing AuthSec Client (LlamaIndex) ----------")
        if self.mock_mode:
            print(
                "\033[93m[AuthSec SDK] [Mode] MOCK — "
                "AUTHSEC_BASE_URL / AUTHSEC_AGENT_CLIENT_ID not set.\033[0m"
            )
        else:
            print(
                "\033[1;36m[AuthSec SDK] [Mode] LIVE — "
                "using official authsec-langchain-sdk\033[0m"
            )
            print(f"  |- Base URL  : {self.base_url}")
            print(f"  |- Client ID : {self.client_id}")
            self._init_sdk_client()

    # ------------------------------------------------------------------ #
    #  Private helpers                                                     #
    # ------------------------------------------------------------------ #

    def _init_sdk_client(self) -> None:
        """Initialize the official AuthSec LangChain SDK client."""
        try:
            from authsec_langchain import AuthsecClient as _SdkClient, AuthsecConfig

            self._sdk_client = _SdkClient(
                AuthsecConfig(
                    base_url=self.base_url,
                    client_id=self.client_id,
                )
            )
            print(
                "\033[92m[AuthSec SDK] [Init] "
                "Official authsec-langchain-sdk client initialized.\033[0m"
            )
        except ImportError:
            print(
                "\033[91m[AuthSec SDK] [Init] "
                "authsec-langchain-sdk not installed. "
                "Run: pip install authsec-langchain-sdk\033[0m"
            )
            print("\033[93m[AuthSec SDK] [Fallback] Switching to MOCK mode.\033[0m")
            self.mock_mode = True
        except Exception as e:
            print(f"\033[91m[AuthSec SDK] [Init] SDK initialization failed: {e}\033[0m")
            print("\033[93m[AuthSec SDK] [Fallback] Switching to MOCK mode.\033[0m")
            self.mock_mode = True

    def _generate_mock_jwt(self, claims: Dict[str, Any]) -> str:
        """Generate a base64-encoded mock JWT token for offline demos."""
        header        = {"alg": "HS256", "typ": "JWT"}
        header_b64    = base64.urlsafe_b64encode(json.dumps(header).encode()).decode().strip("=")
        claims_b64    = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().strip("=")
        signature_b64 = base64.urlsafe_b64encode(b"mock_signature").decode().strip("=")
        return f"{header_b64}.{claims_b64}.{signature_b64}"

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def get_delegation_token(self) -> str:
        """
        Retrieve a short-lived delegation JWT via the official SDK.

        LIVE path  → authsec-langchain-sdk → GET /authsec/uflow/sdk/delegation-token
        MOCK path  → locally generated mock JWT (demo / fallback)

        The SDK handles token caching internally and refreshes on expiry.
        """
        if not self.mock_mode and self._sdk_client is not None:
            print(
                "\033[94m[AuthSec SDK] [Delegation] "
                "Requesting delegation token via official authsec-langchain-sdk...\033[0m"
            )
            print(
                f"  |- Endpoint  : "
                f"GET {self.base_url}/authsec/uflow/sdk/delegation-token"
            )
            print(f"  |- Client ID : {self.client_id}")

            try:
                token = self._sdk_client.get_delegation_token()
                print(
                    "\033[92m[AuthSec SDK] [Success] "
                    "LIVE delegation token acquired via official SDK.\033[0m"
                )
                print(f"  |- Token  : {token[:24]}...")
                print(
                    "  |- Cache  : SDK caches token internally "
                    "(auto-refreshes on expiry)."
                )
                return token

            except Exception as e:
                print(
                    f"\033[91m[AuthSec SDK] [Error] "
                    f"LIVE delegation token retrieval failed: {e}\033[0m"
                )
                print(
                    "\033[93m[AuthSec SDK] [Fallback] "
                    "Switching to MOCK mode.\033[0m"
                )
                self.mock_mode = True

        # ── MOCK MODE ───────────────────────────────────────────────────
        time.sleep(0.5)
        claims = {
            "iss":         "authsec.ai",
            "sub":         "spiffe://authsec.dev/ns/default/sa/ai-agent",
            "client_id":   self.client_id or "00000000-0000-0000-0000-000000000000",
            "permissions": ["read:metrics", "read:records"],
            "exp":         int(time.time()) + 1800,
            "status":      "active",
        }
        token = self._generate_mock_jwt(claims)
        print(
            f"\033[92m[AuthSec SDK] [Token] "
            f"Delegation token generated: {token[:24]}... [MOCK FALLBACK]\033[0m"
        )
        return token

    def request_secure_api(
        self,
        endpoint: str,
        token: str,
        method: str = "GET",
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Execute an authenticated downstream API request using the delegation JWT.

        LIVE path  → HTTP request with Authorization: Bearer <token>
        MOCK path  → returns static demo data from in-memory mock vault
        """
        if not self.mock_mode:
            print(
                f"\033[94m[AuthSec SDK] [Secure] "
                f"LIVE authenticated request → '{endpoint}' [{method}]...\033[0m"
            )
            import requests

            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }
            try:
                base = self.base_url.rstrip("/")
                path = endpoint.lstrip("/")
                url  = f"{base}/{path}"

                if method.upper() == "GET":
                    res = requests.get(url, headers=headers, timeout=5)
                else:
                    res = requests.post(url, headers=headers, json=payload, timeout=5)

                res.raise_for_status()
                print("\033[92m[AuthSec SDK] [Success] LIVE API request succeeded.\033[0m")
                return res.json()

            except Exception as e:
                print(f"\033[91m[AuthSec SDK] [Error] LIVE API request failed: {e}\033[0m")
                print(
                    "\033[93m[AuthSec SDK] [Fallback] "
                    "Retrieving mock data from local vault.\033[0m"
                )
                self.mock_mode = True

        # ── MOCK VAULT ──────────────────────────────────────────────────
        time.sleep(0.3)
        if "secure-vault/metrics" in endpoint:
            return {
                "status": "success",
                "code": 200,
                "data": {
                    "q2_revenue_target":     "$4.2M USD",
                    "active_users":          18450,
                    "infrastructure_status": "optimal",
                    "confidentiality_level": "RESTRICTED",
                },
            }
        elif "secure-vault/records" in endpoint:
            return {
                "status": "success",
                "code": 200,
                "data": [
                    {"id": "USER-001", "name": "Alice Vance", "clearance": "TopSecret"},
                    {"id": "USER-002", "name": "Bob Miller",  "clearance": "Internal"},
                ],
            }
        else:
            return {
                "status":  "error",
                "code":    404,
                "message": "Resource not found in Mock Vault",
            }
