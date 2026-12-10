# Agent-google

Learning project: A2A, remote agents and GCP agent deployment with ADK.
An `incident_triage_agent` calls private remote agents (logs, metrics, remediation) on Cloud Run. Each agent has its own service account, so IAM acts as the "team boundary".

See `PLAN.md` for the plan and `DECISIONS.md` for the decision log. All commands are PowerShell.

## Status

| Part                                                                         | Status                                                    |
| ---------------------------------------------------------------------------- | --------------------------------------------------------- |
| Phase 1: project, APIs, service accounts, roles                              | Done                                                      |
| Phase 2: `demo_app` deployed, traffic script, faults visible in logs       | Done (5xx alert policy created in the console)            |
| Phase 3: `logs_agent` (local test, private deploy, 403 check)              | Done (deployed privately, 403 confirmed) |
| Phase 4: `incident_triage_agent` calling `logs_agent` with ID-token auth | Done |
| Phase 5: `metrics_agent`                                                   | Not started (empty files)                                 |
| Phase 6: `remediation_agent`                                               | Not started (empty files)                                 |
| Phase 7: deploy `incident_triage_agent` to Cloud Run                       | Done (deployed, user granted `run.invoker`) |
| Phase 8: negative tests, audit logs                                          | Not started (`docs/negative-tests.md` is empty)         |

## Structure

```
demo_app/               FastAPI app with deliberate faults (public target, sa-demoapp)
logs_agent/             read-only Cloud Logging agent, served over A2A (sa-logs)
metrics_agent/          placeholder (sa-metrics)
remediation_agent/      placeholder (sa-remediation)
incident_triage_agent/  root agent; RemoteA2aAgent + ID-token auth (sa-triage)
docs/negative-tests.md  placeholder
requirements.txt        local dev dependencies (root venv)
.env                    local model and project settings (not deployed)
```

Each agent folder has its own `Dockerfile` and `requirements.txt` and is its own Cloud Run service.

## Identities

| Service account    | Used by               | Roles                                                                                                                                     |
| ------------------ | --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `sa-demoapp`     | demo-app              | default log writing                                                                                                                       |
| `sa-logs`        | logs-agent            | `roles/logging.viewer`, `roles/aiplatform.user`                                                                                       |
| `sa-metrics`     | metrics-agent         | `roles/monitoring.viewer`, `roles/aiplatform.user`                                                                                    |
| `sa-remediation` | remediation-agent     | `roles/aiplatform.user`, plus `roles/run.developer` on demo-app only and `roles/iam.serviceAccountUser` on `sa-demoapp` (Phase 6) |
| `sa-triage`      | incident_triage_agent | `roles/aiplatform.user`, plus `roles/run.invoker` on each remote agent                                                                |

## 1. Local setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1          # the prompt must show (venv)
pip install -r requirements.txt
```

Always install with the venv active, or use `.\venv\Scripts\python.exe -m pip install ...`. A bare `pip` outside the venv installs into the system Python, and `adk web` then fails with `cannot import name 'logging' from 'google.cloud'`.

`.env` (repo root, local only, loaded by each agent's `agent.py` with `override=False`):

```
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=gcp-ar-uc-1
GOOGLE_CLOUD_LOCATION=global        # the model is served in global; Cloud Run stays in us-central1
AGENT_MODEL=gemini-3.5-flash-lite   # owned by the user, do not change
```

Authenticate:

```powershell
gcloud auth login
gcloud auth application-default login
```

Session variables used by the commands below (redefine them in every new terminal):

```powershell
$PROJECT_ID = "gcp-ar-uc-1"
$REGION = "us-central1"
gcloud config set project $PROJECT_ID
function SA($n) { "sa-$n@$PROJECT_ID.iam.gserviceaccount.com" }
```

## 2. Phase 1: APIs, service accounts, roles

```powershell
gcloud services enable run.googleapis.com aiplatform.googleapis.com logging.googleapis.com monitoring.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com iam.googleapis.com

foreach ($sa in "demoapp","logs","metrics","remediation","triage") {
  gcloud iam service-accounts create "sa-$sa" --display-name="sa-$sa"
}

# Read-only specialists
gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$(SA logs)" --role="roles/logging.viewer"
gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$(SA metrics)" --role="roles/monitoring.viewer"

# Gemini access for every agent
foreach ($sa in "logs","metrics","remediation","triage") {
  gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$(SA $sa)" --role="roles/aiplatform.user"
}
```

Verify:

```powershell
gcloud iam service-accounts list
gcloud projects get-iam-policy $PROJECT_ID --flatten="bindings[].members" --filter="bindings.members:sa-" --format="table(bindings.role,bindings.members)"
```

## 3. Phase 2: demo app

Endpoints: `/healthy` (200), `/fault/errors` (about 50% 500s), `/fault/slow` (3-6 s), `/fault/crash` (`KeyError: 'customer_id'` stack trace), `/config` (500 when `BAD_CONFIG=true`, used later for the rollback scenario).

Run locally (optional), from `demo_app\`:

```powershell
pip install fastapi uvicorn
uvicorn main:app --port 8080
```

Deploy from the repo root. Use `--source .\demo_app` from the root, or `--source .` from inside `demo_app\` (`.\demo_app` from inside the folder fails with "could not find source"):

```powershell
gcloud run deploy demo-app --source .\demo_app --region $REGION --service-account=$(SA demoapp) --allow-unauthenticated
```

The first source deploy asks to create the Artifact Registry repo `cloud-run-source-deploy`; answer `y`.

Generate traffic (run from the repo root, with the `.\` prefix and `-Url`):

```powershell
.\demo_app\traffic.ps1 -Url https://demo-app-694469798841.us-central1.run.app -Rounds 200
# If scripts are blocked:
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Confirm errors reach Cloud Logging:

```powershell
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="demo-app" AND severity>=ERROR' --limit 5 --freshness=15m
```

Alert policy (Console > Monitoring > Alerting > Create policy > PromQL):

```
sum(rate({"__name__"="run.googleapis.com/request_count","monitored_resource"="cloud_run_revision","service_name"="demo-app","response_code_class"="5xx"}[1m])) > 0.1
```

Name it `demo-app-5xx-rate`. Notifications are optional.

## 4. Phase 3: logs agent

`logs_agent/tools.py` has `read_logs(service_name, min_severity, minutes, limit)`, which is read-only. Long messages keep the tail (so the exception line survives), identical messages are merged with an `occurrences` count, and the agent is told to call the tool once (at most 3 times).

`logs_agent/main.py` exposes the agent over A2A with `to_a2a`. The agent card URL comes from `PUBLIC_HOST`, `PUBLIC_PORT` and `PUBLIC_PROTOCOL`.

Test the tool and the agent locally (from the repo root; this runs as your user, not `sa-logs`):

```powershell
.\venv\Scripts\python.exe -c "from logs_agent.tools import read_logs; r=read_logs('demo-app','ERROR',60,20); print(r['status'], r['count'])"
adk web .                       # choose logs_agent, ask "What errors happened in demo-app in the last hour?"
```

Restart `adk web` after changing tool code.

Test the A2A server locally:

```powershell
uvicorn logs_agent.main:a2a_app --port 8001
# open http://localhost:8001/.well-known/agent-card.json
```

### Deploy logs-agent privately (two steps, because the card needs the final URL)

Step 1: deploy with no public access:

```powershell
gcloud run deploy logs-agent --source .\logs_agent --region $REGION --service-account=$(SA logs) --no-allow-unauthenticated --set-env-vars "GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=global,AGENT_MODEL=gemini-3.5-flash-lite,PUBLIC_PROTOCOL=https,PUBLIC_PORT=443"
```

Step 2: read the service URL and set it as `PUBLIC_HOST` (this redeploys a new revision):

```powershell
$HOST_NAME = (gcloud run services describe logs-agent --region $REGION --format="value(status.url)") -replace "https://",""
gcloud run services update logs-agent --region $REGION --update-env-vars "PUBLIC_HOST=$HOST_NAME"
```

Step 3: confirm it is private (expect 403 Forbidden, which is negative test 1):

```powershell
Invoke-WebRequest "https://$HOST_NAME/.well-known/agent-card.json"
```

The `.env` file is not copied into the image, so the model and location are passed with `--set-env-vars`. If the service crashes, check:

```powershell
gcloud run services logs read logs-agent --region $REGION --limit 20
```

## 5. Phase 4: incident_triage_agent (client with ID-token auth)

Only the triage agent has auth code, because only it **calls** a private service. The specialists are servers: Cloud Run checks the caller's ID token against the `run.invoker` IAM binding before the request reaches them. Specialists reach Logging and Gemini through their own service account automatically.

- `incident_triage_agent/auth.py`: an httpx auth hook. For each request it takes the audience from the request URL, fetches an ID token, caches it for 50 minutes and refreshes it. On Cloud Run it uses the metadata server. Locally it impersonates a service account when `IMPERSONATE_SERVICE_ACCOUNT` is set. One client works for every remote agent.
- `incident_triage_agent/agent.py`: `RemoteA2aAgent("logs_agent", agent_card=<LOGS_AGENT_URL>/.well-known/agent-card.json, httpx_client=authed_client())` as a sub-agent. `LOGS_AGENT_URL` defaults to `http://localhost:8001`.

Grants (IAM changes can take a minute or two to apply):

```powershell
# Let sa-triage call the private logs agent
gcloud run services add-iam-policy-binding logs-agent --region $REGION --member="serviceAccount:$(SA triage)" --role="roles/run.invoker"

# Local development only: let your user impersonate sa-triage
gcloud iam service-accounts add-iam-policy-binding $(SA triage) --member="user:YOUR_EMAIL" --role="roles/iam.serviceAccountTokenCreator"
```

Run locally, acting as `sa-triage`:

```powershell
$env:LOGS_AGENT_URL = (gcloud run services describe logs-agent --region $REGION --format="value(status.url)")
$env:IMPERSONATE_SERVICE_ACCOUNT = (SA triage)
adk web .                       # choose incident_triage_agent, ask "Why is demo-app failing?"
```

Expected: it delegates to the remote logs agent and reports `KeyError: 'customer_id'`.

Print a token manually (useful for debugging):

```powershell
gcloud auth print-identity-token --impersonate-service-account=$(SA triage) --audiences=https://<logs-agent-host>
```

## 6. Deploy incident_triage_agent to Cloud Run (Phase 7, untested)

The triage agent needs the logs agent URL, so deploy it after `logs-agent`. Its own `PUBLIC_HOST` is not required, because it is not an A2A server.

```powershell
$LOGS_URL = gcloud run services describe logs-agent --region $REGION --format="value(status.url)"

gcloud run deploy incident-triage-agent --source .\incident_triage_agent --region $REGION --service-account=$(SA triage) --no-allow-unauthenticated --set-env-vars "GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=global,AGENT_MODEL=gemini-3.5-flash-lite,LOGS_AGENT_URL=$LOGS_URL"
```

Do not set `IMPERSONATE_SERVICE_ACCOUNT` on Cloud Run; the service already runs as `sa-triage`.

To change an agent URL later and redeploy, update the env var, which creates a new revision:

```powershell
gcloud run services update incident-triage-agent --region $REGION --update-env-vars "LOGS_AGENT_URL=https://<new-logs-agent-url>"
```

If a remote agent is redeployed under a new URL, also update its own `PUBLIC_HOST` (section 4, step 2).

Call it (private, so an ID token with the service URL as audience is required, and your user needs `roles/run.invoker` on it):

```powershell
$TRIAGE_URL = gcloud run services describe incident-triage-agent --region $REGION --format="value(status.url)"
gcloud run services add-iam-policy-binding incident-triage-agent --region $REGION --member="user:YOUR_EMAIL" --role="roles/run.invoker"
$tok = gcloud auth print-identity-token
Invoke-WebRequest "$TRIAGE_URL/list-apps" -Headers @{Authorization="Bearer $tok"}
```

## 7. Redeploy cheat sheet

| Change                                            | Command                                                                                                                                                    |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Code in `logs_agent`                            | rerun the `gcloud run deploy logs-agent ...` command; `PUBLIC_HOST` is kept from the previous revision                                                 |
| Code in `incident_triage_agent`                 | rerun the `gcloud run deploy incident-triage-agent ...` command                                                                                          |
| Code in `demo_app`                              | rerun the `gcloud run deploy demo-app ...` command                                                                                                       |
| A service URL                                     | `gcloud run services update <svc> --region $REGION --update-env-vars "KEY=value"`                                                                        |
| Break demo-app with bad config (Phase 6 scenario) | `gcloud run deploy demo-app --source .\demo_app --region $REGION --service-account=$(SA demoapp) --allow-unauthenticated --set-env-vars BAD_CONFIG=true` |
| List services and URLs                            | `gcloud run services list --region $REGION`                                                                                                              |
| List revisions                                    | `gcloud run revisions list --service demo-app --region $REGION`                                                                                          |

## 8. Negative tests (Phase 8)

1. Call `logs-agent` with no token: 403.
2. Call it as your own user, or as another service account, without invoker: 403. If you granted yourself invoker for testing, remove it first:
   `gcloud run services remove-iam-policy-binding logs-agent --region $REGION --member="user:YOUR_EMAIL" --role="roles/run.invoker"`
3. Ask the logs agent to deploy a revision: permission denied.
4. Remediation rollback without approval: blocked by the confirmation step.
5. Check Cloud Audit Logs (enable Data Access logs for Cloud Run and Logging) and confirm each action shows the right service account.

## Next phases (handoff for a new chat)

Read this section first. Conventions the next phases must follow:
- Every specialist is a **private** Cloud Run service with its own service account, and an **A2A server** (`to_a2a` in `main.py`, with `PUBLIC_HOST`, `PUBLIC_PORT=443` and `PUBLIC_PROTOCOL=https`), built exactly like `logs_agent/`. Copy its file layout: `__init__.py` (`from . import agent`), `agent.py` (`root_agent`, loads `.env` with `override=False`, model from `AGENT_MODEL`), `tools.py`, `main.py`, `requirements.txt`, `Dockerfile` (`COPY . /app/<folder>`, then `uvicorn <folder>.main:a2a_app`).
- Deploy takes two steps: deploy with `--no-allow-unauthenticated`, then set `PUBLIC_HOST` from the service URL (README section 4).
- `incident_triage_agent` is a plain client and stays that way. It never needs `PUBLIC_HOST`. Only it has auth code (`incident_triage_agent/auth.py`), and the same `authed_client()` works for every remote agent because the token audience comes from each request URL.
- Tools return `{"status": ..., ...}` dicts, cap their inputs, and catch exceptions instead of raising. Keep results compact (merge duplicates, trim long text), because large or truncated results make the model call the tool again and again.
- Each prompt should limit tool calls (for example "call once, at most 3 times").
- Install packages into the venv only (`.\venv\Scripts\python.exe -m pip install ...`), and add them to the root and per-agent `requirements.txt`.
- Do not change `AGENT_MODEL` in `.env`. Record decisions in `DECISIONS.md`.

### Phase 5: metrics_agent (`sa-metrics`, `roles/monitoring.viewer`, `roles/aiplatform.user`)
Files to fill (they exist but are empty): `metrics_agent/{__init__,agent,tools,main}.py`, `requirements.txt`, `Dockerfile`.
1. `tools.py` (read-only, `google-cloud-monitoring`): `get_request_metrics(service_name, minutes)` for request count by `response_code_class`, 5xx rate and latency percentiles (p50/p95/p99 from `run.googleapis.com/request_latencies`), and `list_alerts(service_name)` for open incidents and alert policies. Cap `minutes` (for example 1440) and validate the service name as in `logs_agent/tools.py`.
2. `agent.py`: a metrics specialist, read-only, that reports numbers, trends and whether an alert is firing.
3. Test locally with `adk web .`, then generate traffic with `.\demo_app\traffic.ps1 -Url https://demo-app-694469798841.us-central1.run.app -Rounds 200` and check `/fault/slow` for latency.
4. Deploy `metrics-agent` privately as `sa-metrics` (same two steps as logs-agent), and confirm 403 without a token.
5. Grant `sa-triage` invoker: `gcloud run services add-iam-policy-binding metrics-agent --region $REGION --member="serviceAccount:$(SA triage)" --role="roles/run.invoker"`.
6. In `incident_triage_agent/agent.py`, add a second `RemoteA2aAgent` (`METRICS_AGENT_URL` env var, reusing `_client`), add it to `sub_agents`, and extend the instruction (latency, error rate and alerts go to `metrics_agent`).
7. Redeploy `incident-triage-agent` with the extra env var: `gcloud run services update incident-triage-agent --region $REGION --update-env-vars "METRICS_AGENT_URL=<url>"` (or rerun the full deploy). Remember: the Cloud Run triage service uses its own identity, so do not set `IMPERSONATE_SERVICE_ACCOUNT` there.
8. Ask the triage agent "Is demo-app healthy? What is the error rate and why?" and check that it uses both specialists.

### Phase 6: remediation_agent (`sa-remediation`)
1. `tools.py`: `list_revisions(service_name)` (read), and `rollback_to_revision(service_name, revision)` (write: shifts 100% traffic to a previous revision using the Cloud Run Admin API, `google-cloud-run`). The write tool must require confirmation. Check the current ADK docs for tool confirmation (`FunctionTool(..., require_confirmation=True)`, or a confirmation callback), because the API changes between versions. Restrict it to the `demo-app` service only in code, as a second guard.
2. Scope IAM to the one service, not the project:
   ```powershell
   gcloud run services add-iam-policy-binding demo-app --region $REGION --member="serviceAccount:$(SA remediation)" --role="roles/run.developer"
   gcloud iam service-accounts add-iam-policy-binding $(SA demoapp) --member="serviceAccount:$(SA remediation)" --role="roles/iam.serviceAccountUser"
   ```
3. Deploy privately as `sa-remediation` (two-step `PUBLIC_HOST`), grant `sa-triage` invoker, add a third `RemoteA2aAgent` (`REMEDIATION_AGENT_URL`) to the triage agent, and redeploy it.
4. Create the scenario: deploy a bad revision with `--set-env-vars BAD_CONFIG=true` (see the cheat sheet), run traffic, and let the triage agent diagnose (logs: `PAYMENTS_URL is not set`; metrics: 5xx spike) and propose a rollback. Confirmation behavior across A2A needs checking: the remote agent's confirmation request must reach the user. If it does not, return a "proposed action" from the remediation agent and make the user approve in the triage agent before the call.
5. Verify negative tests 3 and 4 (below).

### Phase 8: negative tests and audit
Fill `docs/negative-tests.md` with the results of the five tests in section 8. Enable Data Access audit logs for Cloud Run and Logging (IAM > Audit Logs), then confirm each action shows the right service account, for example:
```powershell
gcloud logging read 'protoPayload.authenticationInfo.principalEmail:"sa-"' --limit 20 --freshness=1h --format="table(timestamp,protoPayload.authenticationInfo.principalEmail,protoPayload.methodName)"
```
Also evaluate the four demo faults end to end (errors, slow, crash, bad config) with the triage agent, and note the results.

### Later (optional)
- Add eval cases (`adk eval`) for the four faults.
- Move the triage agent to Agent Engine (check custom service account support).
- Put agents in separate GCP projects (cross-project IAM).
- GitHub Actions with Workload Identity Federation for deploys.

### Known open points
- The `/list-apps` call in section 6 is unverified. Confirm the endpoint `adk api_server` exposes.
- The triage agent was deployed from `incident_triage_agent/Dockerfile` (`adk api_server`). It is private, and your user was granted `run.invoker` on it. Remove that grant before running negative test 2 if it should apply to your own user.
- `README.md` section 6 deploy command uses `LOGS_AGENT_URL` only. Update it when adding more agents.
- Record each new decision in `DECISIONS.md` (latest entry: 21).

## Troubleshooting

| Symptom                                                     | Cause and fix                                                                                                     |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| `could not find source [.\demo_app]`                      | You are already inside `demo_app\`. Use `--source .` or run from the repo root.                               |
| `traffic.ps1 is not recognized`                           | Use `.\demo_app\traffic.ps1 -Url <url>` (path prefix, and `-Url` with a hyphen).                              |
| `cannot import name 'logging' from 'google.cloud'`        | Packages were installed outside the venv. Activate `venv` and reinstall.                                        |
| Agent calls `read_logs` again and again                   | Fixed: the tool keeps the exception tail and merges duplicates, and the prompt limits calls. Restart `adk web`. |
| 404 from the model                                          | The model is served only in `global`: keep `GOOGLE_CLOUD_LOCATION=global`.                                    |
| 403 from a remote agent                                     | Missing `roles/run.invoker` for the caller, wrong token audience, or IAM change not yet propagated.             |
| Token error locally                                         | Missing `roles/iam.serviceAccountTokenCreator` on `sa-triage` for your user.                                  |
| Terminal shows `NativeCommandError` after `pip install` | PowerShell reporting pip's "new release available" notice on stderr. Harmless.                                    |
| Lowercase `dockerfile`                                    | Must be `Dockerfile` on Linux and in cloud builds.                                                              |

