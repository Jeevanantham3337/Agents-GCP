import os

from dotenv import load_dotenv
from google.adk.agents import Agent

from .tools import read_logs

# Local runs only; on Cloud Run the env vars are set on the service.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=False)

root_agent = Agent(
    name="logs_agent",
    model=os.getenv("AGENT_MODEL", "gemini-2.5-flash"),
    description="Reads Cloud Run logs and diagnoses errors, stack traces and crash causes for a service.",
    instruction=(
        "You are a logs specialist. You can only read logs; you cannot change anything.\n"
        "Use read_logs to fetch evidence before answering. If no service is named, ask for it.\n"
        "Call read_logs once with the requested window (use minutes=60 for 'last hour'). "
        "Call it again only if the result was empty or you need a different severity or window, "
        "and never more than 3 times in total. Then answer from what you have.\n"
        "Report: what failed, the exact error or exception, the revision, when it started, "
        "and a likely cause. Quote key log lines. Say clearly when logs are not enough to decide."
    ),
    tools=[read_logs],
)
