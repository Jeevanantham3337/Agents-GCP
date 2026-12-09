import os

from google.adk.cli.fast_api import get_fast_api_app

AGENTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "agents")

app = get_fast_api_app(
    agents_dir=AGENTS_DIR,
    session_service_uri=os.getenv("SESSION_SERVICE_URI"),  # e.g. postgresql://... or None
    web=os.getenv("ENABLE_WEB_UI", "false").lower() == "true",
)
