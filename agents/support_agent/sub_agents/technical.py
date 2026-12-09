from google.adk.agents import Agent

from ..config import MODEL
from ..prompts import TECHNICAL_INSTRUCTION

technical_agent = Agent(
    name="technical_agent",
    model=MODEL,
    description="Handles technical troubleshooting and product questions.",
    instruction=TECHNICAL_INSTRUCTION,
)
