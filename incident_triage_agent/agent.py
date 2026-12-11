import os

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.tools.agent_tool import AgentTool

from .auth import authed_client

# Local runs only; on Cloud Run the env vars are set on the service.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=False)

LOGS_AGENT_URL = os.getenv("LOGS_AGENT_URL", "http://localhost:8001").rstrip("/")
METRICS_AGENT_URL = os.getenv("METRICS_AGENT_URL", "http://localhost:8002").rstrip("/")

# Same client (and token logic) can be shared by metrics/remediation remote agents later.
_client = authed_client()

logs_agent = RemoteA2aAgent(
    name="logs_agent",
    description="Remote specialist that reads Cloud Run logs and diagnoses errors and stack traces.",
    agent_card=f"{LOGS_AGENT_URL}/.well-known/agent-card.json",
    httpx_client=_client,
)

metrics_agent = RemoteA2aAgent(
    name="metrics_agent",
    description="Remote specialist that reports request counts, 5xx error rate, latency percentiles and alert status.",
    agent_card=f"{METRICS_AGENT_URL}/.well-known/agent-card.json",
    httpx_client=_client,
)

root_agent = Agent(
    name="incident_triage_agent",
    model=os.getenv("AGENT_MODEL", "gemini-2.5-flash"),
    description="Triages production incidents by delegating to remote specialist agents.",
    instruction=(
        "You triage incidents for Cloud Run services. You have no direct access to logs or metrics; "
        "call the specialist tools.\n"
        "- For errors, stack traces and crash causes, call logs_agent.\n"
        "- For error rate, request counts, latency and alert status, call metrics_agent.\n"
        "If the question has several parts, call every relevant specialist (once each), then combine "
        "their answers. For health or 'why' questions, call both.\n"
        "Summarize the specialists' findings for the user: what is failing, evidence, likely cause, "
        "and a suggested next step. Do not invent facts the specialists did not report."
    ),
    tools=[AgentTool(agent=logs_agent), AgentTool(agent=metrics_agent)],
)
