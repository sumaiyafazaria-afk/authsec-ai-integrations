import os
import sys
import time
from tools import AuthSecSecureFetchTool

def run_real_crew():
    """Runs a real CrewAI flow if API keys are set up."""
    from crewai import Agent, Task, Crew, Process
    
    print("\033[94m[System] [Agent] Launching live CrewAI agent with AuthSec...\033[0m")
    
    # 1. Initialize our AuthSec security tool
    authsec_tool = AuthSecSecureFetchTool()
    
    # 2. Define the security analyst agent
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
    
    # 3. Define the analysis task
    analysis_task = Task(
        description=(
            "Execute the authsec_secure_vault_fetcher tool for the endpoint 'secure-vault/metrics' "
            "using the 'read:metrics' scope. Summarize the returned JSON metrics into a professional "
            "security status report."
        ),
        expected_output="A brief markdown report summarizing the security and business metrics.",
        agent=security_analyst
    )
    
    # 4. Assemble the Crew
    crew = Crew(
        agents=[security_analyst],
        tasks=[analysis_task],
        process=Process.sequential,
        verbose=True
    )
    
    # 5. Kickoff the agent process
    result = crew.kickoff()
    print("\n\033[92m[System] [Success] CrewAI Task Complete!\033[0m")
    print(f"\nFinal Report:\n{result}")

def run_simulated_crew():
    """Runs a high-fidelity console simulation of a CrewAI agent executing the AuthSec workflow."""
    print("\033[93m[System] [Warning] OPENAI_API_KEY not found. Running high-fidelity agent simulation.\033[0m")
    time.sleep(1)
    
    print("\n\033[1;36mCrewAI Agent: Confidential Security Analyst\033[0m")
    print("\033[90mTask: Retrieve protected metrics from 'secure-vault/metrics' using 'read:metrics' scope.\033[0m")
    time.sleep(1.5)
    
    print("\n\033[95mThought:\033[0m I need to fetch the company metrics. Since they are protected, I must use the 'authsec_secure_vault_fetcher' tool with the correct endpoint and scope to negotiate credentials and download the restricted data.")
    time.sleep(1)
    
    print("\033[95mAction:\033[0m authsec_secure_vault_fetcher")
    print("\033[95mAction Input:\033[0m {\"endpoint\": \"secure-vault/metrics\", \"scope\": \"read:metrics\"}")
    time.sleep(1)
    
    # Execute the actual tool locally to show the real logs in the console
    authsec_tool = AuthSecSecureFetchTool()
    tool_output = authsec_tool._run(endpoint="secure-vault/metrics", scope="read:metrics")
    
    time.sleep(1.5)
    print(f"\n\033[95mResponse from Tool:\033[0m\n{tool_output}")
    time.sleep(1.5)
    
    print("\n\033[95mThought:\033[0m The data has been retrieved securely using AuthSec token delegation. Now, I will format this into a professional summary report for the development team.")
    time.sleep(1)
    
    print("\n\033[1;32m[Final Answer] Confidential Security Analysis Report:\033[0m")
    print("----------------------------------------------------------------------")
    print("### AuthSec AI Protected Resource Summary")
    print("- **Source Endpoint**: `/secure-vault/metrics` (Authenticated via JWT)")
    print("- **Authorization Token**: Delegated JWT [Signature Verified]")
    print("- **Infrastructure Health**: Optimal (System status operational)")
    print("- **Key Business Metric**: Q2 Revenue Target is **$4.2M USD**")
    print("- **Active Session Users**: 18,450 concurrent users")
    print("- **Confidentiality Classification**: **RESTRICTED**")
    print("----------------------------------------------------------------------")
    print("\n\033[92m[System] [Success] Simulated CrewAI Task Complete!\033[0m")

if __name__ == "__main__":
    print("==================================================================")
    print("         AuthSec AI - CrewAI Integration Agent Demo               ")
    print("==================================================================")
    
    # If OPENAI_API_KEY is available, we can run the real agent flow. Otherwise, simulate.
    if os.getenv("OPENAI_API_KEY"):
        try:
            run_real_crew()
        except ImportError:
            print("\033[91m[System] Required dependencies ('crewai') not fully installed.\033[0m")
            run_simulated_crew()
    else:
        run_simulated_crew()
