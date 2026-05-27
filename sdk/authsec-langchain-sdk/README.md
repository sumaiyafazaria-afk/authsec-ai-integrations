# authsec-langchain-sdk

AuthSec identity, delegation, and CIBA approval for LangChain agents.

## Installation

```bash
pip install authsec-langchain-sdk
```

## Quick Start

```python
from authsec_langchain import AuthsecClient, AuthsecConfig

client = AuthsecClient(AuthsecConfig(
    base_url="https://prod.api.authsec.ai",
    client_id="your-agent-client-id"
))

# Request a delegation token
token = client.get_delegation_token()
print(token)
```
