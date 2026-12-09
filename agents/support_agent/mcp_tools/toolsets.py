import os


def get_mcp_toolsets() -> list:
    """Build MCP toolsets. Enabled only when MCP_SERVER_URL is set."""
    url = os.getenv("MCP_SERVER_URL")
    if not url:
        return []

    from google.adk.tools.mcp_tool.mcp_session_manager import (
        StreamableHTTPConnectionParams,
    )
    from google.adk.tools.mcp_tool.mcp_toolset import McpToolset

    return [McpToolset(connection_params=StreamableHTTPConnectionParams(url=url))]
