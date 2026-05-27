"""LangChain callback handler that injects the AuthSec delegation token.

Usage:

    from langchain_openai import ChatOpenAI
    from langchain.agents import AgentExecutor
    from authsec_langchain import AuthsecClient, AuthsecConfig, AuthsecCallbackHandler

    client = AuthsecClient(AuthsecConfig(base_url="...", api_token="..."))
    handler = AuthsecCallbackHandler(client)

    agent = AgentExecutor(
        agent=...,
        tools=...,
        callbacks=[handler],
    )

The handler refreshes the delegation token before each tool invocation and
exposes it on the run context so HTTP-based tools can pick it up.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from langchain_core.callbacks.base import BaseCallbackHandler

from authsec_langchain.client import AuthsecClient


class AuthsecCallbackHandler(BaseCallbackHandler):
    """Refresh and surface the AuthSec delegation token at each tool call.

    The token is placed on the run's metadata under "authsec_token" so tools
    can read it via `run_manager.metadata["authsec_token"]`. Tools that
    construct their own HTTP clients are expected to honor this convention.
    """

    raise_error: bool = False

    def __init__(self, client: AuthsecClient):
        self.client = client

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        token = self.client.get_delegation_token()
        if metadata is not None:
            metadata["authsec_token"] = token
