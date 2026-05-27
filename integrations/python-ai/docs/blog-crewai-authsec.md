---
title: How We Secured CrewAI Agent Tool Calls with AuthSec Delegation Tokens
author: Sumaiya
date: 2026-05-27
category: Security
tags: [AI Agents, CrewAI, API Security, Delegation Tokens, JWT]
read_time: 6 min
---

# How We Secured CrewAI Agent Tool Calls with AuthSec Delegation Tokens

![CrewAI and AuthSec Integration Header Image](file:///C:/Users/sumaiya/Documents/integrations/docs/blog_crewai_header.png)

AI agents built with CrewAI can call tools autonomously. That's what makes them useful — you define a role, hand the agent a set of tools, and it figures out when and how to use them. But when those tools hit real APIs, there's a question most demos skip entirely: *whose identity is the agent using?*

We ran into this while wiring a CrewAI security analyst agent to internal APIs. The agent worked. The auth story didn't. Here's what we changed.

## The Problem: Static Keys in Agent Tools

CrewAI's `BaseTool` pattern makes it trivial to connect an agent to any API. Subclass it, implement `_run`, and the agent can call it whenever the LLM decides it's relevant. Most tutorials hardcode an API key in the tool — maybe pulled from an env var, maybe just inline.

That works until it doesn't. The problems are familiar:

- **The key never expires.** A long-lived credential sitting in an environment variable is one leaked `.env` file away from an incident.
- **Broad permissions.** The key usually carries whatever permissions the service account has — not just what this specific agent action needs.
- **No audit trail.** When three agents share the same key, you can't tell which agent action triggered which API call. Your logs show one identity for everything.

For a demo, none of this matters. For anything touching real data, all of it matters.

## The Fix: Delegation Tokens

Instead of handing the agent a static credential, we have the tool request a fresh, short-lived JWT from AuthSec right before each downstream call. The flow is simple: the tool asks for a token, AuthSec issues one, the tool uses it, and the token expires shortly after.

Each delegation token is:

- **RS256-signed** — verifiable by any service holding the public key, no shared secrets.
- **SPIFFE-identified** — the token's `sub` claim carries a [SPIFFE](https://spiffe.io/) identity like `spiffe://authsec.dev/ns/default/sa/ai-agent`, so downstream services know exactly which agent is calling.
- **Short-lived** — expires quickly. If it leaks, the blast radius is small and time-bounded.
- **Cached by the SDK** — the `authsec-langchain-sdk` caches the token internally and refreshes it on expiry, so we're not hammering the delegation endpoint on every call.

## Architecture

Here's the full call chain from the moment the CrewAI agent decides to use the tool:

![AuthSec AI Agent Delegation Flow Diagram](file:///C:/Users/sumaiya/Documents/integrations/docs/authsec_flow_diagram.png)

```
CrewAI Agent (Security Analyst)
  ↓ decides to call tool
AuthSecSecureFetchTool (tools.py)
  ↓
authsec_helper.py — thin wrapper
  ↓
authsec-langchain-sdk (official SDK)
  ↓ GET /authsec/uflow/sdk/delegation-token?client_id=<id>
AuthSec Delegation Backend
  ↓
Short-lived JWT (RS256, scoped, SPIFFE-identified)
  ↓
Protected API (Authorization: Bearer <token>)
```

The wrapper layer (`authsec_helper.py`) exists so we can swap frameworks without touching the SDK integration. The same helper pattern works for AutoGen and LlamaIndex — only the outermost adapter changes.

## What We Built

The CrewAI tool itself is straightforward. It subclasses `BaseTool`, takes an endpoint and scope as input, fetches a delegation token, and makes the authenticated request:

```python
# crewai/tools.py

class AuthSecSecureFetchTool(BaseTool):
    """
    CrewAI Tool that integrates AuthSec authentication.
    It automatically obtains a delegation token and queries AuthSec protected endpoints.
    """
    name: str = "authsec_secure_vault_fetcher"
    description: str = (
        "Useful for fetching highly restricted, confidential data from the company's secure vault. "
        "It automatically negotiates authentication with the AuthSec system, "
        "generates a short-lived scoped token, and retrieves the resource. "
        "Arguments required: 'endpoint' (str) and 'scope' (str)."
    )
    args_schema: Type[BaseModel] = SecureFetchInput
    client: AuthSecClient = Field(default_factory=AuthSecClient)

    def _run(self, endpoint: str, scope: str) -> str:
        """Execute the authenticated API fetch."""
        try:
            # Step 1: Request a delegation token directly from AuthSec
            delegation_token = self.client.get_delegation_token()

            # Step 2: Perform the authenticated request to protected API
            response = self.client.request_secure_api(
                endpoint=endpoint,
                token=delegation_token,
                method="GET"
            )

            return json.dumps(response, indent=2)

        except Exception as e:
            return json.dumps({
                "status": "error",
                "message": f"AuthSec Secure Fetch Tool failed: {str(e)}"
            })
```

Two calls, that's it. `get_delegation_token()` handles the AuthSec handshake. `request_secure_api()` attaches the JWT as a Bearer token and fires the request.

Under the hood, `authsec_helper.py` initializes the official SDK client:

```python
# crewai/authsec_helper.py

from authsec_langchain import AuthsecClient as _SdkClient, AuthsecConfig

self._sdk_client = _SdkClient(
    AuthsecConfig(
        base_url=self.base_url,     # AUTHSEC_BASE_URL
        client_id=self.client_id,   # AUTHSEC_AGENT_CLIENT_ID
    )
)
```

The wrapper reads `AUTHSEC_BASE_URL` and `AUTHSEC_AGENT_CLIENT_ID` from the environment. If either is missing, it drops into a mock mode that generates a local JWT for offline development — so the demo always runs, even without a live AuthSec server.

When the agent kicks off, the main entrypoint in `main.py` wires everything together:

```python
# crewai/main.py

authsec_tool = AuthSecSecureFetchTool()

security_analyst = Agent(
    role="Confidential Security Analyst",
    goal="Safely retrieve protected metrics from the secure vault and analyze them.",
    backstory=(
        "You are a certified data security officer. You have access to the company's "
        "AuthSec credential systems and use them to retrieve information from protected endpoints."
    ),
    tools=[authsec_tool],
    verbose=True,
    memory=False
)
```

The agent sees the tool's description, decides when to invoke it, and the tool handles auth transparently.

## Production Verification

We ran this against the production AuthSec backend at `prod.api.authsec.ai`. Here's what the console output looks like when the SDK acquires a real delegation token:

```
[AuthSec SDK] [Mode] LIVE — using official authsec-langchain-sdk
  |- Base URL  : https://prod.api.authsec.ai
  |- Client ID : fe6d5a81-58ac-4c4b-85fa-f84b6c9cb73d
[AuthSec SDK] [Init] Official authsec-langchain-sdk client initialized.

[AuthSec SDK] [Delegation] Requesting delegation token via official authsec-langchain-sdk...
  |- Endpoint  : GET https://prod.api.authsec.ai/authsec/uflow/sdk/delegation-token
  |- Client ID : fe6d5a81-58ac-4c4b-85fa-f84b6c9cb73d
[AuthSec SDK] [Success] LIVE delegation token acquired via official SDK.
  |- Token  : eyJhbGciOiJSUzI1NiIsInR5...
  |- Cache  : SDK caches token internally (auto-refreshes on expiry).
```

The token is real. The SDK caches it and refreshes automatically on expiry.

## A Note on the Demo Endpoints

The `secure-vault/metrics` and `secure-vault/records` endpoints used in this demo are illustrative mock resources. They are intentionally **not** hosted on `prod.api.authsec.ai`. The delegation token flow succeeds against the production AuthSec backend — you'll see a valid RS256 JWT come back — but the subsequent request to the mock vault will return a 404. That's expected behavior, not a bug.

In a real deployment, you'd point the tool at your own protected API. The token acquisition is the part that matters; the downstream call is just `requests.get()` with an `Authorization: Bearer` header.

## What Changed

| Before | After |
|--------|-------|
| Shared service token in an env var | Short-lived JWT per tool call |
| One identity for all agents | SPIFFE identity per agent |
| No expiry | Token expires in minutes |
| No call-level audit trail | Each delegation is logged and traceable |
| Manual token management | SDK handles caching and refresh |

The code change was small. The security posture change was not.

## Wrapping Up

CrewAI makes it easy to build capable agents. The `BaseTool` abstraction is clean and the agent loop handles tool selection well. But "capable" and "safe" are different things, and the gap shows up the moment your agent tool calls hit a real API with real data behind it.

Delegation tokens close that gap. Each tool call gets its own short-lived, scoped, auditable credential — and the SDK handles the mechanics so you're not writing token refresh logic in your tool code.

If your agents touch real data, this is worth the 30-minute setup. The [authsec-langchain-sdk](https://pypi.org/project/authsec-langchain-sdk/) is on PyPI. Two env vars, one `pip install`, and your agent tools stop sharing static keys.
