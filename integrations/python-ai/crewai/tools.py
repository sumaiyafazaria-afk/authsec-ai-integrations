import json
from typing import Type
from pydantic import BaseModel, Field
from crewai.tools import BaseTool
from authsec_helper import AuthSecClient

class SecureFetchInput(BaseModel):
    """Input schema for the Secure Fetch Tool."""
    endpoint: str = Field(..., description="The protected endpoint to query, e.g., 'secure-vault/metrics' or 'secure-vault/records'.")
    scope: str = Field(..., description="The authorization scope required for this request, e.g., 'read:metrics' or 'read:records'.")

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
        print(f"\n\033[95m[CrewAI Tool Execution] Tool active. Requesting access for endpoint: {endpoint} under scope: '{scope}'\033[0m")
        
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
