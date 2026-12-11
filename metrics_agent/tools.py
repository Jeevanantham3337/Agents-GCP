"""Read-only Cloud Monitoring tools. Needs only roles/monitoring.viewer."""
import os
import time

from google.cloud import monitoring_v3


def _valid_name(name: str) -> bool:
    return bool(name) and name.replace("-", "").replace("_", "").isalnum()


def _project_path() -> str:
    return f"projects/{os.getenv('GOOGLE_CLOUD_PROJECT')}"


def _bucket_bounds(opts, n: int) -> list:
    """Upper bounds for each bucket (underflow bucket first, overflow last = inf)."""
    if opts.exponential_buckets.num_finite_buckets:
        e = opts.exponential_buckets
        edges = [e.scale * (e.growth_factor ** i) for i in range(e.num_finite_buckets + 1)]
    elif opts.linear_buckets.num_finite_buckets:
        l = opts.linear_buckets
        edges = [l.offset + l.width * i for i in range(l.num_finite_buckets + 1)]
    else:
        edges = list(opts.explicit_buckets.bounds)
    return (edges + [float("inf")] * n)[:n] if len(edges) + 1 > n else edges + [float("inf")]


def _percentile(bounds, counts, q: float):
    """Linear-interpolated percentile (ms) from a merged histogram, or None."""
    total = sum(counts) if counts else 0
    if not total or not bounds:
        return None
    target = q * total
    cum = 0
    for i, c in enumerate(counts):
        if c and cum + c >= target:
            lo = bounds[i - 1] if i > 0 else 0.0
            hi = bounds[i]
            if hi == float("inf"):
                return round(lo, 1)
            return round(lo + (hi - lo) * (target - cum) / c, 1)
        cum += c
    return None


def get_request_metrics(service_name: str, minutes: int = 60) -> dict:
    """Gets request counts, 5xx rate and latency percentiles for a Cloud Run service.

    Args:
        service_name: Cloud Run service name, for example "demo-app".
        minutes: How far back to look, in minutes (max 1440).

    Returns:
        A dict with request counts by response class, error rate and latency in ms.
    """
    if not _valid_name(service_name):
        return {"status": "error", "message": "Invalid service name."}
    minutes = max(1, min(minutes, 1440))
    try:
        client = monitoring_v3.MetricServiceClient()
        now = int(time.time())
        interval = monitoring_v3.TimeInterval(
            {"start_time": {"seconds": now - minutes * 60}, "end_time": {"seconds": now}}
        )
        base = (
            'resource.type="cloud_run_revision" '
            f'AND resource.labels.service_name="{service_name}" '
        )

        # Request count by response code class, summed over the window.
        counts: dict = {}
        series = client.list_time_series(
            request={
                "name": _project_path(),
                "filter": base + 'AND metric.type="run.googleapis.com/request_count"',
                "interval": interval,
                "view": monitoring_v3.ListTimeSeriesRequest.TimeSeriesView.FULL,
            }
        )
        for ts in series:
            cls = ts.metric.labels.get("response_code_class", "unknown")
            counts[cls] = counts.get(cls, 0) + sum(p.value.int64_value for p in ts.points)
        total = sum(counts.values())
        errors = counts.get("5xx", 0)

        # Latency: a distribution metric. Merge bucket counts over the window,
        # then estimate percentiles from the merged histogram.
        lat = client.list_time_series(
            request={
                "name": _project_path(),
                "filter": base + 'AND metric.type="run.googleapis.com/request_latencies"',
                "interval": interval,
                "view": monitoring_v3.ListTimeSeriesRequest.TimeSeriesView.FULL,
            }
        )
        bounds = None
        merged: list = []
        for ts in lat:
            for p in ts.points:
                d = p.value.distribution_value
                counts_ = list(d.bucket_counts)
                if not counts_:
                    continue
                b = _bucket_bounds(d.bucket_options, len(counts_))
                if bounds is None:
                    bounds, merged = b, [0] * len(counts_)
                if b != bounds:
                    continue  # skip series with different bucket layout
                for i, c in enumerate(counts_):
                    merged[i] += c
        latency = {
            "p50_ms": _percentile(bounds, merged, 0.50),
            "p95_ms": _percentile(bounds, merged, 0.95),
            "p99_ms": _percentile(bounds, merged, 0.99),
        }

        return {
            "status": "success",
            "window_minutes": minutes,
            "total_requests": total,
            "requests_by_class": counts,
            "error_rate_5xx_percent": round(100 * errors / total, 1) if total else None,
            "latency": latency,
            "note": "Metrics can lag a few minutes. Null means no data in the window.",
        }
    except Exception as exc:  # return the error to the model instead of crashing
        return {"status": "error", "message": str(exc)}


def list_alerts(service_name: str = "") -> dict:
    """Lists alert policies and currently open alert incidents.

    Args:
        service_name: Optional text to match in policy names or conditions, for example "demo-app".

    Returns:
        A dict with alert policies (name, enabled) and a note about firing alerts.
    """
    if service_name and not _valid_name(service_name):
        return {"status": "error", "message": "Invalid service name."}
    try:
        from google.cloud.monitoring_v3 import AlertPolicyServiceClient

        client = AlertPolicyServiceClient()
        policies = []
        for p in client.list_alert_policies(request={"name": _project_path()}):
            text = p.display_name + " " + " ".join(c.display_name for c in p.conditions)
            if service_name and service_name not in text:
                continue
            policies.append({"name": p.display_name, "enabled": bool(p.enabled)})
            if len(policies) >= 20:
                break
        return {
            "status": "success",
            "count": len(policies),
            "policies": policies,
            "note": "Open incident state is not available through this API call; "
            "check the policy in the console or ask for recent 5xx metrics to infer firing.",
        }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
