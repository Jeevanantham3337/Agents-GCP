import os
import sys

import vertexai
from vertexai import agent_engines

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "agents"))
from support_agent.agent import root_agent  # noqa: E402

vertexai.init(
    project=os.environ["GOOGLE_CLOUD_PROJECT"],
    location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
    staging_bucket=os.environ["STAGING_BUCKET"],  # gs://...
)

remote = agent_engines.create(
    agent_engine=agent_engines.AdkApp(agent=root_agent),
    requirements=["google-adk", "google-cloud-aiplatform[agent_engines]"],
    extra_packages=[os.path.join(os.path.dirname(__file__), "..", "agents", "support_agent")],
    display_name="support-agent",
)
print(remote.resource_name)
