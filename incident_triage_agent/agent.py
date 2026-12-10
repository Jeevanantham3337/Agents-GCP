import os

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

from .auth import authed_client

# Local runs only; on Cloud Run the env vars are set on the service.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=False)

LOGS_AGENT_URL = os.getenv("LOGS_AGENT_URL", "http://localhost:8001").rstrip("/")

# Same client (and token logic) can be shared by metrics/remediation remote agents later.
_client = authed_client()

logs_agent = RemoteA2aAgent(
    name="logs_agent",
    description="Remote specialist that reads Cloud Run logs and diagnoses errors and stack traces.",
    agent_card=f"{LOGS_AGENT_URL}/.well-known/agent-card.json",
    httpx_client=_client,
)

root_agent = Agent(
    name="incident_triage_agent",
    model=os.getenv("AGENT_MODEL", "gemini-2.5-flash"),
    description="Triages production incidents by delegating to remote specialist agents.",
    instruction=(
        "You triage incidents for Cloud Run services. You have no direct access to logs or metrics; "
        "delegate to specialists.\n"
        "- For errors, stack traces and crash causes, transfer to logs_agent.\n"
        "Summarize the specialist's findings for the user: what is failing, evidence, likely cause, "
        "and a suggested next step. Do not invent facts the specialists did not report."
    ),
    sub_agents=[logs_agent],
)
