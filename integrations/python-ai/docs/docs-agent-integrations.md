---
title: Agent Framework Integrations — CrewAI, AutoGen, LlamaIndex
description: Wire AuthSec delegation tokens into CrewAI, AutoGen, and LlamaIndex so every agent action carries a cryptographically-scoped identity.
keywords: [AuthSec, CrewAI, AutoGen, LlamaIndex, delegation token, JWT, SPIFFE, AI agent security]
---

# Agent Framework Integrations

AuthSec provides delegation token support for three major AI agent frameworks through the official `authsec-langchain-sdk`. Each integration follows the same security model: the agent requests a short-lived JWT from AuthSec before every downstream API call. The token is RS256-signed, SPIFFE-identified, and scoped to the permissions you configured in the dashboard.

We ship working adapters for **CrewAI**, **AutoGen**, and **LlamaIndex**. All three share a common wrapper (`authsec_helper.py`) that talks to the SDK, so swapping frameworks doesn't change the auth plumbing.

---

## Prerequisites

Before integrating with any framework, complete these steps in the AuthSec dashboard.

### 1. Register the AI Agent

1. In the sidebar, go to **Clients → MCP Servers / AI Agents**.
2. Click **Onboard New Client** → select **AI Agent**.
3. Enter an **AI Agent Name** (e.g., `Security Analyst`).
4. Choose the **Platform** your agent runs on (e.g., Kubernetes).
5. Click **+ Onboard**.

After onboarding, the client detail page shows the **Client ID** — copy it. You'll set it as `AUTHSEC_AGENT_CLIENT_ID` in your environment.

### 2. Create a Trust Delegation

Trust delegation tells AuthSec which roles and actions the agent may request tokens for.

1. In the sidebar, click **Trust Delegation**.
2. Click **Create trust delegation**.
3. Set **Target Type** to **Langchain AI agent**.
4. Under **Client / Application**, select the agent you just registered.
5. Choose the **Allowed Actions** the agent can perform.
6. Set a **Maximum Duration** (use the shortest window that fits your use case).
7. Click **Create Trust Delegation**.

### 3. Install the SDK

```bash
pip install authsec-langchain-sdk
```

Verify:

```bash
python -c "from authsec_langchain import AuthsecClient, AuthsecConfig; print('OK')"
```

Also install the required peer dependencies:

```bash
pip install "langchain>=1.0,<2.0" "langchain-core>=1.0,<2.0" "PyJWT>=2.8" "cryptography>=41"
```

### 4. Set Environment Variables

```bash
# Linux / macOS
export AUTHSEC_BASE_URL="https://prod.api.authsec.ai"
export AUTHSEC_AGENT_CLIENT_ID="your-client-id"
```

```powershell
# Windows PowerShell
$env:AUTHSEC_BASE_URL = "https://prod.api.authsec.ai"
$env:AUTHSEC_AGENT_CLIENT_ID = "your-client-id"
```

| Variable | Required | Description |
|----------|----------|-------------|
| `AUTHSEC_BASE_URL` | Yes | AuthSec server root. SDK appends `/authsec/...` automatically. |
| `AUTHSEC_AGENT_CLIENT_ID` | Yes | UUID from Step 1. Identifies the agent in every token request. |

If either variable is missing, the wrapper automatically falls back to **MOCK mode** — no credentials needed, no network calls, useful for local development.

---

## Architecture

All three integrations share the same delegation flow:

```
Framework Adapter (CrewAI Tool / AutoGen Function / LlamaIndex Reader)
  ↓
authsec_helper.py — thin wrapper
  ↓
authsec-langchain-sdk (official SDK)
  ↓ GET /authsec/uflow/sdk/delegation-token?client_id=<uuid>
AuthSec Delegation Backend
  ↓
Short-lived JWT (RS256, scoped, SPIFFE-identified)
  ↓
Protected API (with Authorization: Bearer header)
```

The wrapper (`authsec_helper.py`) handles:

- **SDK initialization** — creates an `AuthsecClient` from `authsec_langchain` with `base_url` and `client_id`
- **MOCK fallback** — when env vars are missing or the SDK call fails, generates a local mock JWT for offline demos
- **Structured debug logging** — every step (init, token request, API call, fallback) prints a tagged log line
- **Graceful error handling** — network failures don't crash the agent; the wrapper falls back to mock data

Here's the SDK initialization from the actual `authsec_helper.py`:

```python
# From authsec_helper.py — _init_sdk_client()
from authsec_langchain import AuthsecClient as _SdkClient, AuthsecConfig

self._sdk_client = _SdkClient(
    AuthsecConfig(
        base_url=self.base_url,
        client_id=self.client_id,
    )
)
```

---

## CrewAI Integration

**Pattern**: Tool-based delegation — a `BaseTool` subclass requests a delegation token before each API call.

### Key files

| File | Role |
|------|------|
| `crewai/tools.py` | `AuthSecSecureFetchTool` — CrewAI `BaseTool` subclass |
| `crewai/authsec_helper.py` | SDK wrapper (thin layer over `authsec-langchain-sdk`) |
| `crewai/main.py` | Agent + Task + Crew assembly and entry point |

### How it works

1. CrewAI agent decides to call the `authsec_secure_vault_fetcher` tool.
2. The tool's `_run()` method calls `self.client.get_delegation_token()`.
3. The SDK fetches an RS256 JWT from the AuthSec backend.
4. The tool uses the JWT as a `Bearer` token for the downstream API call.
5. The JSON response is returned to the agent for analysis.

### Code — `tools.py`

The full tool class from `crewai/tools.py`:

```python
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

### Code — agent setup in `main.py`

```python
from crewai import Agent, Task, Crew, Process
from tools import AuthSecSecureFetchTool

authsec_tool = AuthSecSecureFetchTool()

security_analyst = Agent(
    role="Confidential Security Analyst",
    goal="Safely retrieve protected metrics from the secure vault and analyze them.",
    backstory="You are a certified data security officer...",
    tools=[authsec_tool],
    verbose=True,
)

analysis_task = Task(
    description=(
        "Execute the authsec_secure_vault_fetcher tool for the endpoint "
        "'secure-vault/metrics' using the 'read:metrics' scope..."
    ),
    expected_output="A brief markdown report summarizing the security and business metrics.",
    agent=security_analyst
)

crew = Crew(
    agents=[security_analyst],
    tasks=[analysis_task],
    process=Process.sequential,
    verbose=True
)
result = crew.kickoff()
```

### Run

```bash
cd integrations/crewai
pip install -r requirements.txt
python main.py
```

**Dependencies** (`requirements.txt`):

```
crewai>=0.28.0
pydantic>=2.0.0
requests>=2.31.0
authsec-langchain-sdk>=0.1.1
langchain>=1.0,<2.0
langchain-core>=1.0,<2.0
PyJWT>=2.8
cryptography>=41
```

---

## AutoGen Integration

**Pattern**: Function-calling delegation — a registered Python function requests a delegation token during AutoGen's conversational execution loop.

### Key files

| File | Role |
|------|------|
| `autogen/main.py` | Agent config, function registration, and chat initiation |
| `autogen/authsec_helper.py` | SDK wrapper (identical interface to CrewAI's) |

### How it works

1. `SecurityAssistant` agent decides to call `fetch_secure_data`.
2. `UserProxy` agent executes the function locally.
3. The function calls `authsec_client.get_delegation_token()`.
4. The SDK fetches an RS256 JWT from the AuthSec backend.
5. The function uses the JWT for the downstream API call.
6. The result is returned to the assistant for analysis.

### Code — function + registration from `main.py`

```python
from authsec_helper import AuthSecClient

authsec_client = AuthSecClient()

def fetch_secure_data(endpoint: str, scope: str) -> str:
    """
    Retrieves restricted data from a company vault by authenticating through AuthSec AI.

    Args:
        endpoint: The protected endpoint (e.g., 'secure-vault/metrics' or 'secure-vault/records').
        scope: The permission scope required (e.g., 'read:metrics' or 'read:records').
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
        return json.dumps({"status": "error", "message": f"AuthSec integration failed: {str(e)}"})
```

Registration with AutoGen's agent system:

```python
import autogen

assistant = autogen.AssistantAgent(
    name="SecurityAssistant",
    system_message="You are a helpful AI assistant representing the Security Operations Team...",
    llm_config=llm_config,
)

user_proxy = autogen.UserProxyAgent(
    name="UserProxy",
    human_input_mode="NEVER",
    max_consecutive_auto_reply=3,
    is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("TERMINATE"),
)

autogen.register_function(
    fetch_secure_data,
    caller=assistant,
    executor=user_proxy,
    name="fetch_secure_data",
    description="Retrieves restricted data from a company vault by authenticating through AuthSec AI."
)

user_proxy.initiate_chat(
    assistant,
    message="Please retrieve the Q2 business metrics from the secure vault..."
)
```

### Run

```bash
cd integrations/autogen
pip install -r requirements.txt
python main.py
```

**Dependencies** (`requirements.txt`):

```
pyautogen>=0.2.0
requests>=2.31.0
authsec-langchain-sdk>=0.1.1
langchain>=1.0,<2.0
langchain-core>=1.0,<2.0
PyJWT>=2.8
cryptography>=41
```

> **Note:** If `OPENAI_API_KEY` is not set, the demo runs a high-fidelity simulation that still exercises the real AuthSec token flow.

---

## LlamaIndex Integration

**Pattern**: Reader-based ingestion — a custom `BaseReader` authenticates with AuthSec before ingesting protected data into a vector store.

### Key files

| File | Role |
|------|------|
| `llamaindex/custom_reader.py` | `AuthSecSecureReader` — LlamaIndex `BaseReader` subclass |
| `llamaindex/authsec_helper.py` | SDK wrapper |
| `llamaindex/main.py` | Ingestion pipeline + query demo |

### How it works

1. `AuthSecSecureReader.load_data()` is called with an endpoint and scope.
2. The reader calls `self.client.get_delegation_token()`.
3. The SDK fetches an RS256 JWT from the AuthSec backend.
4. The reader fetches data using the JWT and parses it into `Document` objects with metadata.
5. Documents are indexed into a `VectorStoreIndex`.
6. A query engine answers natural-language questions against the secured data.

### Code — `custom_reader.py`

```python
from authsec_helper import AuthSecClient

class AuthSecSecureReader(BaseReader):
    """
    Custom LlamaIndex Reader that ingests data from AuthSec-protected APIs.
    Authenticates dynamically, fetches restricted records, and returns them as Document objects.
    """
    def __init__(self, authsec_client: AuthSecClient = None):
        self.client = authsec_client or AuthSecClient()

    def load_data(self, endpoint: str, scope: str) -> List[Document]:
        """Loads document data from a secure endpoint."""
        try:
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

            payload = response.get("data")
            documents = []

            # Parse the payload into standard LlamaIndex Documents with metadata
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
            elif isinstance(payload, dict):
                text_content = json.dumps(payload, indent=2)
                metadata = {
                    "source_endpoint": endpoint,
                    "ingestion_auth": "AuthSec AI Verified",
                    "confidentiality": payload.get("confidentiality_level", "RESTRICTED")
                }
                doc = Document(text=text_content, metadata=metadata)
                documents.append(doc)

            return documents

        except Exception as e:
            return [Document(
                text=f"ERROR: Ingestion failed due to authorization layer failure: {e}",
                metadata={"source_endpoint": endpoint, "status": "failed"}
            )]
```

### Code — ingestion pipeline from `main.py`

```python
from llama_index.core import VectorStoreIndex
from custom_reader import AuthSecSecureReader

reader = AuthSecSecureReader()

# Ingest documents from secure database endpoints
documents = reader.load_data(endpoint="secure-vault/records", scope="read:records")

# Create the standard LlamaIndex Vector Store index
index = VectorStoreIndex.from_documents(documents)

# Query the vector index in natural language
query_engine = index.as_query_engine()
response = query_engine.query("List all people loaded from the database and their clearance levels.")
```

### Run

```bash
cd integrations/llamaindex
pip install -r requirements.txt
python main.py
```

**Dependencies** (`requirements.txt`):

```
llama-index-core>=0.10.0
requests>=2.31.0
authsec-langchain-sdk>=0.1.1
langchain>=1.0,<2.0
langchain-core>=1.0,<2.0
PyJWT>=2.8
cryptography>=41
```

---

## Delegation Token Endpoint Reference

The SDK calls one endpoint under the hood:

| Method | Path | Auth |
|--------|------|------|
| `GET` | `/authsec/uflow/sdk/delegation-token?client_id=<id>` | None (client_id is the identity) |

Set `base_url` to your AuthSec server root — the SDK appends `/authsec/...` automatically.

### Response

```json
{
  "token": "<RS256 JWT>",
  "expires_at": "2026-06-26T06:35:53Z",
  "ttl_seconds": 2592000,
  "client_id": "fe6d5a81-58ac-4c4b-85fa-f84b6c9cb73d",
  "tenant_id": "c2f3789e-8a0d-4308-b128-743676dde0c4",
  "spiffe_id": "spiffe://example.org/tenants/<tid>/agents/mcp-agent/<cid>",
  "permissions": ["admin:access", "clients:read", "..."],
  "status": "active"
}
```

The SDK caches the token internally and only hits the network on first call or after expiry.

---

## SPIFFE Identity Model

Each agent receives a SPIFFE ID embedded in the JWT:

```
spiffe://example.org/tenants/<tenant_id>/agents/mcp-agent/<client_id>
```

This gives you:

- **Cryptographically verifiable agent identity** — downstream services can validate the JWT signature and extract the SPIFFE subject without calling back to AuthSec
- **Tenant isolation** — agents from different tenants get different SPIFFE trust domains
- **Cross-service traceability** — the SPIFFE ID shows up in logs on both sides of the call
- **Compliance-ready audit trail** — every token issuance is logged with the full SPIFFE identity

---

## LIVE vs MOCK Mode

The wrapper detects the mode automatically at initialization:

| | **LIVE** | **MOCK** |
|---|------|------|
| Env vars required | `AUTHSEC_BASE_URL` + `AUTHSEC_AGENT_CLIENT_ID` | None |
| Token source | AuthSec backend (real RS256 JWT) | Local mock generator (`_generate_mock_jwt`) |
| Network required | Yes | No |
| Use case | Production, staging, integration testing | Demos, development, offline testing |

From the wrapper's init logic:

```python
self.base_url  = base_url  or os.getenv("AUTHSEC_BASE_URL")
self.client_id = client_id or os.getenv("AUTHSEC_AGENT_CLIENT_ID")

# LIVE mode requires both base_url and client_id
self.mock_mode = not (self.base_url and self.client_id)
```

If a LIVE token request fails (network error, 404, etc.), the wrapper falls back to MOCK automatically so the agent pipeline doesn't crash.

---

## Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `404 Client not found` | `client_id` not registered or no trust delegation exists | Register the agent in the AuthSec dashboard and create a trust delegation (Steps 1–2) |
| `400 Invalid client_id format` | Trailing characters in UUID (e.g., URL-encoded quote `%27`) | Ensure `client_id` is a clean UUID with no extra characters |
| `ImportError: authsec_langchain` | SDK not installed | Run `pip install authsec-langchain-sdk` |
| `ConnectionError` / SSL errors | Wrong URL scheme or unreachable server | Check `AUTHSEC_BASE_URL` — use `https://` for production, `http://` for local dev |
| Mode shows `MOCK` when `LIVE` expected | Env vars not set in the current shell session | Verify with `echo $AUTHSEC_BASE_URL` (bash) or `echo $env:AUTHSEC_BASE_URL` (PowerShell) |
| `LIVE API request failed: 404` on `secure-vault/*` | Expected — demo endpoints are mock resources | See the note below about demo endpoints |

---

## Important Note: Demo Endpoints

> **The `secure-vault/metrics` and `secure-vault/records` endpoints used in these demos are illustrative mock resources.** They are intentionally **not** hosted on `prod.api.authsec.ai`. The delegation token acquisition succeeds against the real AuthSec backend; the subsequent 404 on `secure-vault/*` is expected behavior, not a bug.
>
> In production, you would point your tools, functions, or readers at your own protected APIs. The delegation token works the same way — pass it as `Authorization: Bearer <token>` to any service that validates AuthSec-issued JWTs.

---

## Related Resources

- [AuthSec LangChain SDK docs](https://docs.authsec.dev/sdk/langchain) — the base SDK these integrations build on
- [Blog: Securing AI Agent API Calls](https://authsec.ai/blogs/securing-ai-agent-api-calls-authsec-langchain) — architecture walkthrough
- [PyPI: authsec-langchain-sdk](https://pypi.org/project/authsec-langchain-sdk/) — package page
- [GitHub: authsec-ai](https://github.com/authsec-ai/authsec-ai) — source repository
