"""AuthSec identity + delegation for LangChain agents.

Public surface for v0.1:

    from authsec_langchain import (
        AuthsecClient,
        AuthsecConfig,
        AuthsecCallbackHandler,
        CIBARequiredError,
        CIBADeniedError,
    )

The client wraps the existing AuthSec HTTP endpoints. No server changes are
required; this package only consumes them.
"""

from authsec_langchain.client import AuthsecClient, AuthsecConfig
from authsec_langchain.callback import AuthsecCallbackHandler
from authsec_langchain.errors import (
    AuthsecError,
    CIBADeniedError,
    CIBARequiredError,
    CIBATimeoutError,
    DelegationError,
)

__all__ = [
    "AuthsecClient",
    "AuthsecConfig",
    "AuthsecCallbackHandler",
    "AuthsecError",
    "CIBARequiredError",
    "CIBADeniedError",
    "CIBATimeoutError",
    "DelegationError",
]

__version__ = "0.1.1"
