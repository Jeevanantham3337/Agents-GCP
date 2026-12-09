"""Build agents at runtime from configuration."""
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# Registry of tools that configs may reference by name.
TOOL_REGISTRY: dict[str, list] = {}


def build_agent(name: str, instruction: str, tool_names=(), model="gemini-2.0-flash") -> Agent:
    tools = [t for n in tool_names for t in TOOL_REGISTRY.get(n, [])]
    return Agent(name=name, model=model, instruction=instruction, tools=tools)


async def run_agent(agent: Agent, user_id: str, session_id: str, text: str) -> str | None:
    # Use a persistent session service in production.
    service = InMemorySessionService()
    await service.create_session(app_name="runtime_app", user_id=user_id, session_id=session_id)
    runner = Runner(agent=agent, app_name="runtime_app", session_service=service)
    message = types.Content(role="user", parts=[types.Part(text=text)])
    async for event in runner.run_async(user_id=user_id, session_id=session_id, new_message=message):
        if event.is_final_response():
            return event.content.parts[0].text
    return None
