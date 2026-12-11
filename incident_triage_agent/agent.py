import os
import re

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.tools import FunctionTool, ToolContext
from google.adk.tools.agent_tool import AgentTool

from .auth import authed_client

# Local runs only; on Cloud Run the env vars are set on the service.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=False)

LOGS_AGENT_URL = os.getenv("LOGS_AGENT_URL", "http://localhost:8001").rstrip("/")
METRICS_AGENT_URL = os.getenv("METRICS_AGENT_URL", "http://localhost:8002").rstrip("/")
REMEDIATION_AGENT_URL = os.getenv("REMEDIATION_AGENT_URL", "http://localhost:8003").rstrip("/")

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

remediation_agent = RemoteA2aAgent(
    name="remediation_agent",
    description="Remote specialist that lists demo-app revisions and rolls traffic back to an earlier revision (write action).",
    agent_card=f"{REMEDIATION_AGENT_URL}/.well-known/agent-card.json",
    httpx_client=_client,
)

_remediation_tool = AgentTool(agent=remediation_agent)
_REVISION_RE = re.compile(r"^demo-app-[a-z0-9-]+$")


async def list_demo_app_revisions(tool_context: ToolContext) -> dict:
    """Lists demo-app revisions and the current traffic split (read-only, no approval needed)."""
    result = await _remediation_tool.run_async(
        args={"request": "LIST"},
        tool_context=tool_context,
    )
    return {"status": "success", "result": result}


async def propose_remediation(diagnosis: str, tool_context: ToolContext) -> dict:
    """Asks remediation_agent whether rolling back demo-app is the right remedy (read-only).

    Args:
        diagnosis: Evidence from logs_agent and metrics_agent: symptom, exact error text, affected
            revision, when errors started, and the error rate.
    """
    result = await _remediation_tool.run_async(
        args={"request": f"PROPOSE {diagnosis[:2000]}"},
        tool_context=tool_context,
    )
    return {"status": "success", "proposal": result}


async def rollback_demo_app(revision: str, rationale: str, tool_context: ToolContext) -> dict:
    """Rolls demo-app back so 100% of traffic goes to the given revision. The user must approve.

    Args:
        revision: Revision name from an earlier 'rollback' proposal, for example "demo-app-00001-p42".
        rationale: Why this rollback fixes the problem, shown to the user when approving.
    """
    if not _REVISION_RE.match(revision or ""):
        return {"status": "error", "message": "Invalid revision name for demo-app."}
    result = await _remediation_tool.run_async(
        args={"request": f"EXECUTE ROLLBACK {revision}"},
        tool_context=tool_context,
    )
    return {"status": "done", "result": result}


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
        "- To see demo-app revisions, call list_demo_app_revisions.\n"
        "Fixing demo-app:\n"
        "1. Diagnose first with logs_agent and metrics_agent. Match the error to the endpoint the "
        "user named; do not attribute one endpoint's error to another.\n"
        "2. Call propose_remediation with the evidence: symptom, exact error text, affected "
        "revision, when errors started, error rate.\n"
        "3. If the proposal action is 'rollback', call rollback_demo_app with its target_revision "
        "and rationale. ADK asks the user to approve; do not ask in chat yourself. If the action is "
        "'none' or 'investigate', do not roll back; explain why and suggest a next step.\n"
        "4. After a successful rollback, call metrics_agent to check that the 5xx rate is falling "
        "(metrics lag a few minutes) and report it. Never claim a rollback happened unless the "
        "tool returned success.\n"
        "Summarize the specialists' findings for the user: what is failing, evidence, likely cause, "
        "and a suggested next step. Do not invent facts the specialists did not report."
    ),
    tools=[
        AgentTool(agent=logs_agent),
        AgentTool(agent=metrics_agent),
        list_demo_app_revisions,
        propose_remediation,
        FunctionTool(rollback_demo_app, require_confirmation=True),
    ],
)
