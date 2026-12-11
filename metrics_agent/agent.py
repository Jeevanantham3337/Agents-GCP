import os

from dotenv import load_dotenv
from google.adk.agents import Agent

from .tools import get_request_metrics, list_alerts

# Local runs only; on Cloud Run the env vars are set on the service.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=False)

root_agent = Agent(
    name="metrics_agent",
    model=os.getenv("AGENT_MODEL", "gemini-2.5-flash"),
    description="Reports Cloud Run request counts, 5xx error rate, latency percentiles and alert status for a service.",
    instruction=(
        "You are a metrics specialist. You can only read metrics and alerts; you cannot change anything.\n"
        "Use get_request_metrics for request counts, error rate and latency, and list_alerts for "
        "alert policies and open incidents. If no service is named, ask for it.\n"
        "Call each tool once (use minutes=60 for 'last hour'). Call again only if the result was empty "
        "or you need a different window, and never more than 3 calls in total. Then answer.\n"
        "Report numbers with units, the error rate, p50/p95/p99 latency, any trend, and whether an "
        "alert is firing. Say clearly when data is missing (metrics can lag by a few minutes)."
    ),
    tools=[get_request_metrics, list_alerts],
)
