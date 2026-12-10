"""A2A server entrypoint (used by Cloud Run): uvicorn logs_agent.main:a2a_app"""
import os

from google.adk.a2a.utils.agent_to_a2a import to_a2a

from .agent import root_agent

# PUBLIC_HOST / PUBLIC_PORT / PUBLIC_PROTOCOL are what the agent card advertises as its URL.
# Cloud Run: PUBLIC_HOST=<service>-<hash>.<region>.run.app PUBLIC_PORT=443 PUBLIC_PROTOCOL=https
a2a_app = to_a2a(
    root_agent,
    host=os.getenv("PUBLIC_HOST", "localhost"),
    port=int(os.getenv("PUBLIC_PORT", "8001")),
    protocol=os.getenv("PUBLIC_PROTOCOL", "http"),
)
