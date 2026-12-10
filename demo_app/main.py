"""Demo app that fails on purpose, so the agents have incidents to investigate."""
import logging
import os
import random
import time

from fastapi import FastAPI, HTTPException

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("demo-app")

app = FastAPI(title="demo-app")

# Fault 4 (bad config): set BAD_CONFIG=true on a new revision to break /config.
BAD_CONFIG = os.getenv("BAD_CONFIG", "false").lower() == "true"


@app.get("/")
def root():
    return {"status": "ok", "revision": os.getenv("K_REVISION", "local")}


@app.get("/healthy")
def healthy():
    log.info("healthy request served")
    return {"status": "ok"}


@app.get("/fault/errors")
def fault_errors():
    """Fault 1: random 5xx errors (~50%)."""
    if random.random() < 0.5:
        log.error("simulated database connection failure: connection refused (db-primary:5432)")
        raise HTTPException(status_code=500, detail="database unavailable")
    return {"status": "ok"}


@app.get("/fault/slow")
def fault_slow():
    """Fault 2: high latency."""
    delay = random.uniform(3, 6)
    log.warning("slow downstream call, sleeping %.1fs", delay)
    time.sleep(delay)
    return {"status": "slow", "delay": round(delay, 1)}


@app.get("/fault/crash")
def fault_crash():
    """Fault 3: unhandled exception with a stack trace in the logs."""
    log.info("processing order")
    data = {"order_id": 42}
    return {"customer": data["customer_id"]}  # KeyError -> 500


@app.get("/config")
def config():
    """Fault 4: bad config introduced by a new revision."""
    if BAD_CONFIG:
        log.error("invalid configuration: PAYMENTS_URL is not set")
        raise HTTPException(status_code=500, detail="misconfigured")
    return {"status": "ok"}
