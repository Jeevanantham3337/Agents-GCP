"""Read-only Cloud Logging tools. Needs only roles/logging.viewer."""
import os
from datetime import datetime, timedelta, timezone

from google.cloud import logging as cloud_logging

_VALID_SEVERITIES = {"DEBUG", "INFO", "NOTICE", "WARNING", "ERROR", "CRITICAL"}


def read_logs(
    service_name: str,
    min_severity: str = "ERROR",
    minutes: int = 30,
    limit: int = 20,
) -> dict:
    """Reads recent Cloud Run logs for a service.

    Args:
        service_name: Cloud Run service name, for example "demo-app".
        min_severity: Minimum severity: DEBUG, INFO, NOTICE, WARNING, ERROR or CRITICAL.
        minutes: How far back to look, in minutes (max 1440).
        limit: Maximum number of entries to return (max 50).

    Returns:
        A dict with status and a list of log entries (newest first).
    """
    severity = min_severity.upper()
    if severity not in _VALID_SEVERITIES:
        return {"status": "error", "message": f"Invalid severity. Use one of {sorted(_VALID_SEVERITIES)}"}
    minutes = max(1, min(minutes, 1440))
    limit = max(1, min(limit, 50))
    # Keep the service name safe inside the filter.
    if not service_name.replace("-", "").replace("_", "").isalnum():
        return {"status": "error", "message": "Invalid service name."}

    since = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
    flt = (
        'resource.type="cloud_run_revision" '
        f'AND resource.labels.service_name="{service_name}" '
        f"AND severity>={severity} "
        f'AND timestamp>="{since}"'
    )
    try:
        client = cloud_logging.Client(project=os.getenv("GOOGLE_CLOUD_PROJECT"))
        entries = client.list_entries(
            filter_=flt, order_by=cloud_logging.DESCENDING, max_results=limit
        )
        results = []
        seen = {}
        for e in entries:
            payload = e.payload if isinstance(e.payload, str) else str(e.payload)
            # Stack traces end with the exception; keep the tail, not the head.
            message = payload if len(payload) <= 1200 else "..." + payload[-1200:]
            # Skip request-log entries that carry no text; they only repeat the status.
            if not payload or payload == "None":
                continue
            if message in seen:
                seen[message]["occurrences"] += 1
                continue
            item = {
                "time": e.timestamp.isoformat() if e.timestamp else None,
                "severity": e.severity,
                "revision": (e.resource.labels or {}).get("revision_name"),
                "message": message,
                "occurrences": 1,
            }
            seen[message] = item
            results.append(item)
        return {
            "status": "success",
            "count": len(results),
            "note": "Identical messages are merged; see 'occurrences'. An empty list means no matching logs.",
            "entries": results,
        }
    except Exception as exc:  # return the error to the model instead of crashing
        return {"status": "error", "message": str(exc)}
