"""Cloud Run remediation tools.

list_revisions is read-only and returns the facts needed to judge a rollback.
rollback_to_revision changes traffic. It is guarded in code (demo-app only, target must be an
existing, ready, older revision without BAD_CONFIG=true) and by IAM (sa-remediation has
run.developer on demo-app only). User approval is enforced by the caller (the triage agent).
"""
import os
import time

from google.cloud import run_v2

ALLOWED_SERVICE = "demo-app"


def _region() -> str:
    return os.getenv("CLOUD_RUN_REGION", "us-central1")


def _service_path(service_name: str) -> str:
    project = os.getenv("GOOGLE_CLOUD_PROJECT")
    return f"projects/{project}/locations/{_region()}/services/{service_name}"


def _valid_name(name: str) -> bool:
    return bool(name) and name.replace("-", "").isalnum()


def _info(r) -> dict:
    """Compact facts about one revision."""
    bad = any(e.name == "BAD_CONFIG" and e.value.lower() == "true" for c in r.containers for e in c.env)
    ready = any(c.type_ == "Ready" and c.state.name == "CONDITION_SUCCEEDED" for c in r.conditions)
    return {
        "revision": r.name.rsplit("/", 1)[-1],
        "created": r.create_time.isoformat() if r.create_time else None,
        "BAD_CONFIG": bad,
        "ready": ready,
    }


def _serving_revisions(service) -> dict:
    """Maps revision name -> traffic percent. Resolves 'latest' to the latest ready revision."""
    serving = {}
    for t in service.traffic:
        name = t.revision or service.latest_ready_revision.rsplit("/", 1)[-1]
        serving[name] = serving.get(name, 0) + t.percent
    return serving


def list_revisions(service_name: str = ALLOWED_SERVICE, limit: int = 10) -> dict:
    """Lists recent revisions of a Cloud Run service with facts for judging a rollback.

    Args:
        service_name: Cloud Run service name, for example "demo-app".
        limit: Maximum number of revisions to return (max 20).

    Returns:
        A dict with the revisions (newest first), each with creation time, readiness,
        BAD_CONFIG flag and traffic percent, plus the revision currently serving traffic.
    """
    if not _valid_name(service_name):
        return {"status": "error", "message": "Invalid service name."}
    limit = max(1, min(limit, 20))
    try:
        service = run_v2.ServicesClient().get_service(name=_service_path(service_name))
        serving = _serving_revisions(service)
        revisions = []
        for r in run_v2.RevisionsClient().list_revisions(parent=_service_path(service_name)):
            item = _info(r)
            item["traffic_percent"] = serving.get(item["revision"], 0)
            revisions.append(item)
        revisions.sort(key=lambda x: x["created"] or "", reverse=True)
        return {
            "status": "success",
            "service": service_name,
            "currently_serving": serving,
            "revisions": revisions[:limit],
        }
    except Exception as exc:  # return the error to the model instead of crashing
        return {"status": "error", "message": str(exc)}


def rollback_to_revision(service_name: str, revision: str) -> dict:
    """Sends 100% of traffic for demo-app to an earlier, healthy revision.

    Only call this when the request says EXECUTE ROLLBACK (user approval already obtained).

    Args:
        service_name: Must be "demo-app".
        revision: Revision name, for example "demo-app-00001-p42".

    Returns:
        A dict with the new traffic split, or an error explaining why it was refused.
    """
    if service_name != ALLOWED_SERVICE:
        return {"status": "error", "message": f"Rollback is allowed only for '{ALLOWED_SERVICE}'."}
    if not _valid_name(revision) or not revision.startswith(f"{ALLOWED_SERVICE}-"):
        return {"status": "error", "message": "Invalid revision name for demo-app."}
    try:
        client = run_v2.ServicesClient()
        rev_client = run_v2.RevisionsClient()
        service = client.get_service(name=_service_path(service_name))
        serving = _serving_revisions(service)

        base = _service_path(service_name)
        target = _info(rev_client.get_revision(name=f"{base}/revisions/{revision}"))
        if serving.get(revision) == 100:
            return {"status": "error", "message": f"{revision} already serves 100% of traffic."}
        if not target["ready"]:
            return {"status": "error", "message": f"{revision} is not ready."}
        if target["BAD_CONFIG"]:
            return {"status": "error", "message": f"{revision} has BAD_CONFIG=true."}
        newest_serving = max(
            (_info(rev_client.get_revision(name=f"{base}/revisions/{n}")) for n in serving),
            key=lambda i: i["created"] or "",
        )
        if (target["created"] or "") >= (newest_serving["created"] or ""):
            return {"status": "error", "message": f"{revision} is not older than the serving revision."}

        del service.traffic[:]
        service.traffic.append(
            run_v2.TrafficTarget(
                type_=run_v2.TrafficTargetAllocationType.TRAFFIC_TARGET_ALLOCATION_TYPE_REVISION,
                revision=revision,
                percent=100,
            )
        )
        # Do not call .result(): it polls the operation, which needs run.operations.get
        # (not granted on a single service). Poll the service itself instead.
        client.update_service(service=service)
        path = _service_path(service_name)
        current = None
        for _ in range(30):
            time.sleep(4)
            current = client.get_service(name=path)
            if any(s.revision == revision and s.percent == 100 for s in current.traffic_statuses):
                break
        else:
            return {
                "status": "pending",
                "message": f"Update submitted but traffic is not on {revision} yet. Check list_revisions.",
            }
        return {
            "status": "success",
            "service": service_name,
            "traffic": [
                {"revision": s.revision or "LATEST", "percent": s.percent} for s in current.traffic_statuses
            ],
        }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
