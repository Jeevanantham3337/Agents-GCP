# Agent-google

A learning project for A2A (Agent-to-Agent), remote agents and agent deployment on Google Cloud with ADK.

An `incident_triage_agent` coordinates private remote agents (logs, metrics, remediation) running on Cloud Run. Each agent has its own service account, so IAM marks the team boundary.

See `PLAN.md` for the plan and `DECISIONS.md` for the decision log.

## Status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Project, APIs, service accounts, roles | Done |
| 2 | `demo_app` on Cloud Run with deliberate faults | Done |
| 3 | `logs_agent` (local test, private deploy, 403 check) | Done |
| 4 | `incident_triage_agent` calls `logs_agent` with ID-token auth | Done |
| 5 | `metrics_agent` (latency from histogram buckets) | Done |
| 6 | `remediation_agent` (propose, approve, guarded rollback) | Done (local and Cloud Run) |
| 7 | Deploy `incident_triage_agent` to Cloud Run | Done |
| 8 | Negative tests and audit logs | Not started |
| 9 | CI/CD with GitHub Actions and Workload Identity Federation | Not started |

## Structure

```
demo_app/               FastAPI app with deliberate faults (public target)
logs_agent/             read-only Cloud Logging agent, served over A2A
metrics_agent/          read-only Cloud Monitoring agent, served over A2A
remediation_agent/      revision proposals and guarded rollback, served over A2A
incident_triage_agent/  coordinator (A2A client, ID-token auth)
docs/negative-tests.md  negative test plan and results (placeholder)
requirements.txt        local development dependencies
```

Each agent folder has its own `Dockerfile` and `requirements.txt` and is deployed as its own Cloud Run service.

## Identities

Each service runs as a dedicated service account, and each role is limited to what the agent needs.

| Service account | Used by | Roles |
| --- | --- | --- |
| `sa-demoapp` | demo-app | Default log writing |
| `sa-logs` | logs-agent | `roles/logging.viewer`, `roles/aiplatform.user` |
| `sa-metrics` | metrics-agent | `roles/monitoring.viewer`, `roles/aiplatform.user` |
| `sa-remediation` | remediation-agent | `roles/aiplatform.user`; `roles/run.developer` on demo-app only; `roles/iam.serviceAccountUser` on `sa-demoapp`; `roles/artifactregistry.reader` on the source-deploy repository only |
| `sa-triage` | incident_triage_agent | `roles/aiplatform.user`; `roles/run.invoker` on each remote agent |

## Local setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Install packages only with the venv active. Otherwise `adk web` can fail with import errors.

Settings are read from a local `.env` file at the repo root. It is not deployed and is not committed. Create it yourself with the variables each agent expects (see the agent's `agent.py`). Set the model location to the one that serves your chosen model.

Authenticate:

```powershell
gcloud auth login
gcloud auth application-default login
```

## Phase 2: demo app

Endpoints:

- `/healthy`: returns 200.
- `/fault/errors`: about 50% 500 responses.
- `/fault/slow`: 3 to 6 second responses.
- `/fault/crash`: `KeyError` stack trace.
- `/config`: returns 500 when `BAD_CONFIG=true`. Used for the rollback scenario.

Deploy from the repo root:

```powershell
gcloud run deploy demo-app --source .\demo_app --region $REGION --service-account=<sa-demoapp> --allow-unauthenticated
```

Generate traffic:

```powershell
.\demo_app\traffic.ps1 -Url <demo-app-url> -Rounds 200
```

## Private A2A agents (logs, metrics, remediation)

Each specialist is an A2A server built with `to_a2a`. Its agent card URL comes from `PUBLIC_HOST`, `PUBLIC_PORT` and `PUBLIC_PROTOCOL`.

Deploy in two steps, because the agent card needs the final URL:

1. Deploy with `--no-allow-unauthenticated` and the agent's service account.
2. Read the service URL and set `PUBLIC_HOST` with `--update-env-vars`.

Then confirm the service is private: a request without a token returns 403.

Use `--update-env-vars` for later changes. `--set-env-vars` replaces all variables and drops `PUBLIC_HOST`.

## Incident triage agent

The triage agent is the only client that sends credentials. `incident_triage_agent/auth.py` attaches a Cloud Run ID token for each request, and the token audience comes from the request URL.

The triage agent calls the specialists through `AgentTool`, so it can combine several answers in one turn. It calls the remediation agent through local tools.

Locally, the triage agent can impersonate its service account so that the calls match production permissions.

## Phase 6: remediation with approval

Approval happens in the triage agent. The remediation agent never rolls back on its own request:

1. `propose_remediation` asks the remediation agent for a proposal: `rollback`, `none` or `investigate`, with a target revision and a rationale.
2. `rollback_demo_app` runs only after the user confirms. It is a local tool with `require_confirmation=True`.
3. `rollback_to_revision` checks its own guards before it changes traffic. It rejects targets that are not `demo-app`, not ready, newer than the serving revision, marked bad, or already serving 100%.
4. The tool polls the service to confirm that traffic moved. It does not wait on the Cloud Run operation.

A code bug present in every revision gets `none`, because a rollback does not fix it.

Known gap: anything with invoker access to the remediation service can skip the approval. Only `sa-triage` has that access.

## Scenario

1. Deploy a bad revision of demo-app with `BAD_CONFIG=true`.
2. Generate traffic.
3. Ask the triage agent: "demo-app is returning 500s on /config. Diagnose and fix it."
4. Expected: a `rollback` proposal, an approval prompt, then traffic on the previous good revision.

Reset the test:

```powershell
gcloud run services update-traffic demo-app --region $REGION --to-revisions <bad-revision>=100
```

## Redeploy reference

| Change | Command |
| --- | --- |
| Code in a specialist | Redeploy with `gcloud run deploy`, without `--set-env-vars` |
| Code in the triage agent | Redeploy with `gcloud run deploy`, with all three agent URLs set |
| Code in demo-app | Redeploy with `gcloud run deploy --source .\demo_app` |
| One environment variable | `gcloud run services update <service> --update-env-vars "KEY=value"` |
| List services | `gcloud run services list --region $REGION` |
| List revisions | `gcloud run revisions list --service <service> --region $REGION` |

## Negative tests (Phase 8)

1. Call a specialist with no token: expect 403.
2. Call a specialist as a user or service account without invoker: expect 403.
3. Ask the logs agent to deploy a revision: expect permission denied.
4. Call the remediation rollback without approval: expect it to be blocked.
5. Check Cloud Audit Logs to confirm each action shows the correct service account.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `could not find source` | Run from the repo root, or use `--source .` from inside the folder. |
| `cannot import name 'logging' from 'google.cloud'` | Packages were installed outside the venv. Activate it and reinstall. |
| 404 from the model | The model is served only in some locations. Check `GOOGLE_CLOUD_LOCATION`. |
| 403 from a remote agent | Missing `roles/run.invoker` for the caller, wrong token audience, or IAM not yet propagated. |
| Token error locally | Missing `roles/iam.serviceAccountTokenCreator` for your user on the triage service account. |
| Agent card shows `localhost` | `PUBLIC_HOST` was removed by `--set-env-vars`. Set it again with `--update-env-vars`. |
| Rollback denied on image read | Grant `roles/artifactregistry.reader` on the source-deploy repository to `sa-remediation`. |
| `run.operations.get` denied after a rollback | The tool waited on the operation. It now polls the service instead. |
| `NativeCommandError` after `pip install` | PowerShell shows pip's update notice on stderr. Harmless. |
| `dockerfile` not found | The file must be named `Dockerfile` with a capital D. |
