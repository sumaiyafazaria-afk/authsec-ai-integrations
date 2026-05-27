import os
import sys
import time
import json
from authsec_helper import AuthSecClient

# Initialize the AuthSec Client helper
authsec_client = AuthSecClient()

def fetch_secure_data(endpoint: str, scope: str) -> str:
    """
    Retrieves restricted data from a company vault by authenticating through AuthSec AI.
    
    Args:
        endpoint: The protected endpoint (e.g., 'secure-vault/metrics' or 'secure-vault/records').
        scope: The permission scope required (e.g., 'read:metrics' or 'read:records').
    """
    print(f"\n\033[95m[AutoGen Executor] Tool Invoked: fetch_secure_data(endpoint='{endpoint}', scope='{scope}')\033[0m")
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

def run_real_autogen():
    """Runs a real AutoGen agent conversational loop if dependencies and API keys are ready."""
    import autogen
    
    print("\033[94m[System] [Agent] Launching live AutoGen agent workflow with AuthSec...\033[0m")
    
    # Configure LLM using standard environment configuration
    llm_config = {
        "config_list": [
            {
                "model": "gpt-4",
                "api_key": os.getenv("OPENAI_API_KEY")
            }
        ],
        "temperature": 0.0
    }
    
    # 1. Define the Assistant Agent (receives requests and writes function calls)
    assistant = autogen.AssistantAgent(
        name="SecurityAssistant",
        system_message=(
            "You are a helpful AI assistant representing the Security Operations Team. "
            "You have access to a tool named 'fetch_secure_data' to fetch restricted corporate data. "
            "When asked to check metrics or database files, generate a tool call with the appropriate "
            "endpoint and scope. Suggest endpoints like 'secure-vault/metrics' or 'secure-vault/records'. "
            "Always explain what data you successfully got and close with 'TERMINATE' once the goal is reached."
        ),
        llm_config=llm_config,
    )
    
    # 2. Define the User Proxy Agent (runs the Python tools and reports back to assistant)
    user_proxy = autogen.UserProxyAgent(
        name="UserProxy",
        human_input_mode="NEVER",
        max_consecutive_auto_reply=3,
        is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("TERMINATE"),
        code_execution_config={"use_docker": False}
    )
    
    # 3. Register our AuthSec function with AutoGen
    autogen.register_function(
        fetch_secure_data,
        caller=assistant,
        executor=user_proxy,
        name="fetch_secure_data",
        description="Retrieves restricted data from a company vault by authenticating through AuthSec AI."
    )
    
    # 4. Start conversational interaction
    user_proxy.initiate_chat(
        assistant,
        message="Please retrieve the Q2 business metrics from the secure vault (use endpoint 'secure-vault/metrics' and scope 'read:metrics') and analyze them."
    )
    print("\n\033[92m[System] [Success] AutoGen Conversational Workflow Complete!\033[0m")

def run_simulated_autogen():
    """Runs a high-fidelity console simulation of AutoGen agent-to-agent negotiation."""
    print("\033[93m[System] [Warning] OPENAI_API_KEY not found. Running high-fidelity AutoGen simulation.\033[0m")
    time.sleep(1)
    
    print("\n\033[1;36m>>> INITIATING CHAT (UserProxy -> SecurityAssistant) <<<\033[0m")
    print("\033[90mUserProxy:\033[0m \"Please retrieve the Q2 business metrics from the secure vault (use endpoint 'secure-vault/metrics' and scope 'read:metrics') and analyze them.\"\n")
    time.sleep(2)
    
    print("\033[1;32mSecurityAssistant:\033[0m")
    print("To analyze the Q2 business metrics, I need to fetch them from our secure vault. I will call the `fetch_secure_data` function with the appropriate metrics endpoint and required permission scope.")
    print("\n\033[95m***** Suggested Tool Call *****\033[0m")
    print("Function: fetch_secure_data")
    print("Arguments: {\"endpoint\": \"secure-vault/metrics\", \"scope\": \"read:metrics\"}")
    print("\033[95m********************************\033[0m\n")
    time.sleep(2.5)
    
    print("\033[1;33mUserProxy (executing tool):\033[0m")
    tool_output = fetch_secure_data(endpoint="secure-vault/metrics", scope="read:metrics")
    time.sleep(1.5)
    
    print(f"\n\033[90mTool Output Returned to SecurityAssistant:\033[0m\n{tool_output}\n")
    time.sleep(2)
    
    print("\033[1;32mSecurityAssistant:\033[0m")
    print("The metrics have been successfully retrieved via AuthSec Token Delegation!")
    print("\n### Analysis Report")
    print("1. **Financial Target**: Q2 Revenue target is set at **$4.2M USD** (Level: RESTRICTED).")
    print("2. **System Load**: Active concurrent user base is **18,450 users**.")
    print("3. **System Integrity**: All infrastructure components are operating at **optimal** capacity.")
    print("\nThis completes the investigation. Authentication token was successfully validated against the AuthSec registry.")
    print("\nTERMINATE")
    time.sleep(1.5)
    
    print("\n\033[92m[System] [Success] Simulated AutoGen Conversational Workflow Complete!\033[0m")

if __name__ == "__main__":
    print("==================================================================")
    print("         AuthSec AI - AutoGen Integration Agent Demo              ")
    print("==================================================================")
    
    if os.getenv("OPENAI_API_KEY"):
        try:
            run_real_autogen()
        except ImportError:
            print("\033[91m[System] Required dependencies ('pyautogen') not fully installed.\033[0m")
            run_simulated_autogen()
    else:
        run_simulated_autogen()
