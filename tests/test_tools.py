import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "agents"))

from support_agent.tools.tickets import create_ticket  # noqa: E402


def test_create_ticket():
    result = create_ticket("Login fails", "high")
    assert result["priority"] == "high"
    assert result["status"] == "open"
