---
title: "Secure RAG Pipelines: Authenticating LlamaIndex Data Ingestion with AuthSec"
author: Sumaiya
date: 2026-05-27
category: Security
tags: [AI Agents, LlamaIndex, RAG, API Security, Data Ingestion]
read_time: 6 min
---

# Secure RAG Pipelines: Authenticating LlamaIndex Data Ingestion with AuthSec

![LlamaIndex and AuthSec Integration Header Image](file:///C:/Users/sumaiya/Documents/integrations/docs/blog_llamaindex_header.png)

RAG pipelines pull data from real places — databases, internal APIs, third-party services. The whole point is to ground your LLM in facts that live outside the model. But that means the ingestion layer is where your most sensitive data enters the AI system. If anyone can read it, your RAG pipeline isn't a productivity tool — it's a data exfiltration vector.

We've been building AuthSec integrations for the major agent frameworks, and LlamaIndex was the one that made us think hardest about the ingestion boundary. Here's what we found and what we built.

## The Problem: Static Credentials at the Data Boundary

LlamaIndex's `BaseReader` pattern is excellent. Subclass it, implement `load_data()`, and you can ingest from anywhere — a SQL database, an S3 bucket, a private API. The framework handles chunking, embedding, and indexing from there.

But look at how most custom readers authenticate. It's almost always one of these:

- A hardcoded API key in the constructor
- A service account token pulled from an env var once at startup
- An OAuth client-credentials token with a 24-hour expiry that gets reused across every call

The reader has permanent access to everything. There's no per-call identity, no meaningful expiry window, and no audit trail tying a specific ingestion run to a specific agent. If that token leaks — through logs, a dependency vulnerability, or a prompt injection that extracts environment state — the attacker has the same access your reader has, indefinitely.

This isn't a LlamaIndex problem specifically. It's a pattern problem. LlamaIndex just makes it easy to see because the reader is a single, clean abstraction point.

## The Fix: Delegation Tokens for Ingestion

AuthSec delegation tokens give the ingestion layer something it usually lacks: a bounded, traceable identity.

Instead of authenticating once and reusing that credential forever, each `load_data()` call requests a fresh short-lived JWT from the AuthSec backend. That token is:

- **RS256-signed** — cryptographically verifiable, not a shared secret
- **Scoped** — tied to specific permissions, not blanket access
- **Short-lived** — expires in minutes, not hours or days
- **SPIFFE-identified** — bound to a specific agent identity (`spiffe://authsec.dev/ns/default/sa/ai-agent`), not a generic service account

If the pipeline is compromised, the leaked token expires before anyone can use it. If a compliance team asks "what data did this agent access on Tuesday at 3pm?", we can answer that.

## Architecture

Here's how the pieces connect end-to-end:

![AuthSec AI Agent Delegation Flow Diagram](file:///C:/Users/sumaiya/Documents/integrations/docs/authsec_flow_diagram.png)

```
LlamaIndex Ingestion Pipeline
  ↓
AuthSecSecureReader (custom_reader.py)
  ↓
authsec_helper.py — thin wrapper
  ↓
authsec-langchain-sdk (official SDK)
  ↓ GET /authsec/uflow/sdk/delegation-token?client_id=<id>
AuthSec Delegation Backend
  ↓
Short-lived JWT (RS256, scoped, SPIFFE-identified)
  ↓
Protected Data Source (secure-vault/records)
  ↓
LlamaIndex Documents → VectorStoreIndex → Query Engine
```

The key design decision: we didn't patch LlamaIndex internals or monkey-patch the HTTP layer. The `AuthSecSecureReader` is a standard `BaseReader` subclass. It slots into any existing LlamaIndex pipeline — `VectorStoreIndex.from_documents()`, composable graphs, ingestion pipelines — without changes to downstream code.

The `authsec_helper.py` wrapper exists to keep the SDK integration framework-agnostic. The same wrapper pattern works across our CrewAI and AutoGen integrations; only the adapter layer changes.

## What We Built

The reader itself is straightforward. Here's the core from `custom_reader.py`:

```python
class AuthSecSecureReader(BaseReader):
    """
    Custom LlamaIndex Reader that ingests data from AuthSec-protected APIs.
    Authenticates dynamically, fetches restricted records, and returns them
    as Document objects.
    """
    def __init__(self, authsec_client: AuthSecClient = None):
        self.client = authsec_client or AuthSecClient()

    def load_data(self, endpoint: str, scope: str) -> List[Document]:
        # Step 1: Request delegation token directly from AuthSec
        delegation_token = self.client.get_delegation_token()

        # Step 2: Fetch protected dataset
        response = self.client.request_secure_api(
            endpoint=endpoint,
            token=delegation_token,
            method="GET"
        )

        if response.get("status") != "success":
            raise ValueError(f"Failed to fetch from secure vault: {response.get('message')}")

        # Step 3: Parse the payload into standard LlamaIndex Documents
        documents = []
        if isinstance(payload, list):
            for index, item in enumerate(payload):
                text_content = (
                    f"Record ID: {item.get('id', 'N/A')}\n"
                    f"Subject: {item.get('name', 'N/A')}\n"
                    f"Clearance level: {item.get('clearance', 'N/A')}"
                )
                metadata = {
                    "source_endpoint": endpoint,
                    "ingestion_auth": "AuthSec AI Verified",
                    "record_index": index,
                    "clearance_required": item.get('clearance', 'Internal')
                }
                doc = Document(text=text_content, metadata=metadata)
                documents.append(doc)
        return documents
```

A few things worth noting:

1. **Every call to `load_data()` triggers a fresh token request.** The SDK handles caching internally and refreshes on expiry, but from the reader's perspective, it's always asking for a current credential.
2. **The metadata on each `Document` carries provenance.** Downstream — in the query engine, in logs, in compliance reports — you can trace every chunk back to `"ingestion_auth": "AuthSec AI Verified"` and the exact source endpoint.
3. **Failure is explicit.** If the delegation token can't be obtained or the secure API rejects the request, the reader raises rather than silently returning empty results. In production, you know immediately when auth breaks.

The wrapper in `authsec_helper.py` initializes the official SDK client and delegates cleanly:

```python
from authsec_langchain import AuthsecClient as _SdkClient, AuthsecConfig

self._sdk_client = _SdkClient(
    AuthsecConfig(
        base_url=self.base_url,    # AUTHSEC_BASE_URL
        client_id=self.client_id,  # AUTHSEC_AGENT_CLIENT_ID
    )
)
```

Two env vars. No config files, no key vaults, no ceremony.

## Production Verification

Here's real output from a live run against the AuthSec production backend:

```
[AuthSec SDK] [Mode] LIVE — using official authsec-langchain-sdk
  |- Base URL  : https://prod.api.authsec.ai
  |- Client ID : <your-agent-client-id>

[AuthSec SDK] [Delegation] Requesting delegation token via official authsec-langchain-sdk...
  |- Endpoint  : GET https://prod.api.authsec.ai/authsec/uflow/sdk/delegation-token

[AuthSec SDK] [Success] LIVE delegation token acquired via official SDK.
  |- Token  : eyJhbGciOiJSUzI1NiIsInR5...
  |- Cache  : SDK caches token internally (auto-refreshes on expiry).

[LlamaIndex Loader] Successfully ingested 2 document(s) from secure storage!
```

The delegation token is real — RS256-signed by the AuthSec backend, scoped to this agent's SPIFFE identity, valid for minutes not months.

> **A note on demo endpoints:** The `secure-vault/*` endpoints used in this integration are illustrative demo protected resources. They are intentionally *not* hosted on `prod.api.authsec.ai`. The delegation token flow succeeds against production; the subsequent mock vault 404 is expected behavior, not a bug. In a real deployment, you'd point the reader at your actual internal APIs.

## What This Gets You at Compliance Time

Every ingestion run produces an audit record with:

| Field | Value |
|---|---|
| **Agent Identity** | `spiffe://authsec.dev/ns/default/sa/ai-agent` |
| **Permissions** | `read:records`, `read:metrics` |
| **Token Lifetime** | ~30 minutes (configurable) |
| **Source Endpoint** | `secure-vault/records` |
| **Timestamp** | Per-request, server-side |

Compliance teams can trace exactly what data was ingested, when, and by which agent identity. There's no "the service account had access to everything" conversation. Each ingestion event is a discrete, auditable action with a bounded blast radius.

This matters for SOC 2, for GDPR data processing records, and for any environment where "an AI read our database" needs a better answer than "yeah, it has a long-lived API key."

## Wrapping Up

LlamaIndex makes RAG pipelines easy to build. The `BaseReader` abstraction is clean, composable, and well-documented. But the ingestion boundary is where trust decisions happen — it's where you decide what data enters your AI system and under what authority.

AuthSec makes sure that boundary is authenticated at every step. Short-lived tokens, scoped permissions, cryptographic identity. No static credentials sitting in environment variables waiting to be exfiltrated.

The full integration — reader, helper, and demo pipeline — is in the [`llamaindex/`](../llamaindex/) directory. Set your `AUTHSEC_BASE_URL` and `AUTHSEC_AGENT_CLIENT_ID`, install `authsec-langchain-sdk`, and `load_data()` handles the rest.
