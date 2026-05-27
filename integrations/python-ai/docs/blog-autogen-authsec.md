---
title: Securing AutoGen's Multi-Agent Conversations with AuthSec Trust Delegation
author: Sumaiya
date: 2026-05-27
category: Security
tags: [AI Agents, AutoGen, API Security, Delegation Tokens, Multi-Agent]
read_time: 6 min
---

# Securing AutoGen's Multi-Agent Conversations with AuthSec Trust Delegation

![AutoGen and AuthSec Integration Header Image](file:///C:/Users/sumaiya/Documents/integrations/docs/blog_autogen_header.png)

AutoGen's conversational pattern is deceptively elegant. You define an `AssistantAgent` that reasons about a task, pair it with a `UserProxyAgent` that can actually execute code, and let the two negotiate in a loop until the job is done. The assistant thinks; the proxy acts.

It works great—until the proxy acts on a real API. Then you have to answer a question that AutoGen doesn't answer for you: *whose credentials is this function call using?*

## The Problem: Static Keys in a Multi-Agent Loop

AutoGen's `register_function()` makes it trivially easy to give an agent API access. You write a Python function, register it, and the assistant can suggest calls that the proxy executes automatically. Three lines and your agent can hit any endpoint.

Most implementations we've seen follow the same pattern: a long-lived service token, loaded from an environment variable, baked into the function body. The assistant decides to call the function, the proxy runs it, and the request goes out with a static key that has broad access. Every call looks the same to the downstream API—same identity, same permissions, no per-call audit trail.

This is fine for a demo. It's not fine for anything you'd actually deploy. The token doesn't expire on any useful timescale. There's no way to trace which agent invocation triggered which API call. And if the key leaks, every function call the agent has ever made is reproducible by an attacker.

## The Fix: Delegation Tokens

We replaced the static credential with AuthSec delegation tokens. The idea is straightforward: instead of loading a permanent key at startup, each function execution requests a fresh, short-lived JWT from the AuthSec backend. The token is:

- **Short-lived** — minutes, not months
- **SPIFFE-identified** — the `sub` claim carries a SPIFFE identity (`spiffe://authsec.dev/ns/default/sa/ai-agent`), so you know exactly which agent principal made the call
- **Scoped** — permissions are declared in the token claims, not inferred from a service account
- **Cached and auto-refreshed** — the SDK handles this internally; you don't manage token lifecycle

The net effect: the proxy still executes functions the same way, but each call now carries its own verifiable identity.

## Architecture

Here's how the pieces fit together in our AutoGen integration:

![AuthSec AI Agent Delegation Flow Diagram](file:///C:/Users/sumaiya/Documents/integrations/docs/authsec_flow_diagram.png)

```
SecurityAssistant (cognitive layer — AssistantAgent)
  ↓ suggests tool call
UserProxy (execution layer — UserProxyAgent)
  ↓ executes function
fetch_secure_data() in main.py
  ↓
authsec_helper.py — thin wrapper
  ↓
authsec-langchain-sdk (official SDK)
  ↓ GET /authsec/uflow/sdk/delegation-token?client_id=<id>
AuthSec Delegation Backend
  ↓
Short-lived JWT (RS256, scoped, SPIFFE-identified)
  ↓
Protected API (with Authorization: Bearer header)
```

Two things to note. First, `authsec_helper.py` is intentionally thin—it wraps the official `authsec-langchain-sdk` with framework-agnostic error handling and a mock fallback for offline demos. The SDK does the real work: constructing the delegation request, managing caches, and handling token refresh. Second, the same `authsec-langchain-sdk` package powers our CrewAI and LlamaIndex integrations. The wrapper changes; the SDK doesn't.

## What We Built

The registered function is compact. The entire AuthSec flow—token acquisition, authenticated request, error handling—happens inside `fetch_secure_data()`:

```python
def fetch_secure_data(endpoint: str, scope: str) -> str:
    """
    Retrieves restricted data from a company vault by authenticating
    through AuthSec AI.
    """
    try:
        # Step 1: Request delegation token directly from AuthSec
        delegation_token = authsec_client.get_delegation_token()

        # Step 2: Perform request on secure endpoint
        result = authsec_client.request_secure_api(
            endpoint=endpoint,
            token=delegation_token
        )
        return json.dumps(result, indent=2)

    except Exception as e:
        return json.dumps({
            "status": "error",
            "message": f"AuthSec integration failed: {str(e)}"
        })
```

Registration with AutoGen is a single call:

```python
autogen.register_function(
    fetch_secure_data,
    caller=assistant,
    executor=user_proxy,
    name="fetch_secure_data",
    description="Retrieves restricted data from a company vault "
                "by authenticating through AuthSec AI."
)
```

The `caller` is the `AssistantAgent` that decides when to invoke the function. The `executor` is the `UserProxyAgent` that actually runs it. AutoGen handles the negotiation—the assistant suggests the tool call, the proxy executes, and the result flows back into the conversation.

Under the hood, `authsec_helper.py` initializes the SDK client from two environment variables:

```python
from authsec_langchain import AuthsecClient as _SdkClient, AuthsecConfig

self._sdk_client = _SdkClient(
    AuthsecConfig(
        base_url=self.base_url,    # AUTHSEC_BASE_URL
        client_id=self.client_id,  # AUTHSEC_AGENT_CLIENT_ID
    )
)
```

If either variable is missing, or if the SDK call fails at runtime, the wrapper falls back to mock mode automatically. No crash, no manual intervention—just structured log output telling you what happened.

## Production Verification

We ran this against the production AuthSec backend at `https://prod.api.authsec.ai`. Here's what the console output looks like when the delegation flow succeeds:

```
[AuthSec SDK] [Mode] LIVE — using official authsec-langchain-sdk
  |- Base URL  : https://prod.api.authsec.ai
  |- Client ID : <agent-uuid>

[AuthSec SDK] [Delegation] Requesting delegation token via official authsec-langchain-sdk...
  |- Endpoint  : GET https://prod.api.authsec.ai/authsec/uflow/sdk/delegation-token

[AuthSec SDK] [Success] LIVE delegation token acquired via official SDK.
  |- Token  : eyJhbGciOiJSUzI1NiIsInR5...
  |- Cache  : SDK caches token internally (auto-refreshes on expiry).
```

The token is a real RS256-signed JWT issued by the AuthSec backend. The SDK caches it and handles refresh transparently—subsequent calls within the token's lifetime reuse the cached value without hitting the network.

## A Note on Demo Endpoints

The `secure-vault/metrics` and `secure-vault/records` endpoints referenced in this integration are illustrative demo resources. They are intentionally **not** hosted on `prod.api.authsec.ai`. When running in LIVE mode, the delegation token flow succeeds against production—you get a real, signed JWT back. The subsequent request to a `secure-vault/*` path returns a 404 because those endpoints don't exist on the production server. This is expected behavior, not a bug.

The wrapper detects the 404 and falls back to its local mock vault, which returns realistic demo data so the AutoGen conversation can complete:

```python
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
```

To wire this up against a real protected API, just point `endpoint` at an actual resource that validates the Bearer token.

## What Changed

Before and after, concretely:

| Before (static key) | After (delegation tokens) |
|---|---|
| One long-lived API key loaded at startup | Fresh JWT per function execution |
| Every call uses the same identity | SPIFFE-backed per-call identity |
| No way to correlate agent action → API call | Token claims tie each request to an agent principal |
| Key rotation is a manual process | SDK handles token refresh automatically |
| Leaked key = persistent access | Leaked token expires in minutes |

The function signature didn't change. The AutoGen registration didn't change. The assistant's system prompt didn't change. We swapped the credential layer underneath without touching the agent logic above.

## Wrapping Up

AutoGen makes multi-agent conversations easy. An assistant reasons, a proxy acts, and the framework handles the back-and-forth. But "the proxy acts" is doing a lot of heavy lifting when that action is an authenticated API call.

AuthSec delegation tokens give each of those actions a proper identity—short-lived, scoped, auditable. The integration is a thin wrapper over the official SDK, which means the same pattern works whether you're using AutoGen, CrewAI, or LlamaIndex. The framework adapter changes; the trust model doesn't.

The full integration code is in [`autogen/`](../autogen/) — `main.py` for the agent setup, `authsec_helper.py` for the SDK wrapper. Run `python main.py` to see it work in mock mode, or set `AUTHSEC_BASE_URL` and `AUTHSEC_AGENT_CLIENT_ID` to go live.
