from google.adk.agents import Agent

from .config import MODEL
from .mcp_tools.toolsets import get_mcp_toolsets
from .prompts import ROOT_INSTRUCTION
from .sub_agents.billing import billing_agent
from .sub_agents.technical import technical_agent
from .tools.knowledge import search_knowledge_base
from .tools.tickets import create_ticket

root_agent = Agent(
    name="support_agent",
    model=MODEL,
    instruction=ROOT_INSTRUCTION,
    tools=[create_ticket, search_knowledge_base, *get_mcp_toolsets()],
    sub_agents=[billing_agent, technical_agent],
)
