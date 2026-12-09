from google.adk.agents import Agent

from ..config import MODEL
from ..prompts import BILLING_INSTRUCTION

billing_agent = Agent(
    name="billing_agent",
    model=MODEL,
    description="Handles billing, invoices, refunds and payments.",
    instruction=BILLING_INSTRUCTION,
)
