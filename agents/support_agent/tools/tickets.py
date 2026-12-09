def create_ticket(title: str, priority: str = "normal") -> dict:
    """Create a support ticket and return its id.

    Args:
        title: Short summary of the issue.
        priority: One of "low", "normal", "high".
    """
    return {"id": "T-123", "title": title, "priority": priority, "status": "open"}
