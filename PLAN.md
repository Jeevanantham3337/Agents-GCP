# Plan: A2A, Remote Agents and GCP Deployment

Goal: learn ADK, A2A, remote agents and GCP deployment by building an incident triage agent that calls private remote specialist agents, each with its own service account.

## Target structure

```
demo_app/            # Cloud Run app you break on purpose (public target)
logs_agent/          # ADK agent exposed via A2A (sa-logs)
  agent.py  tools.py  Dockerfile  requirements.txt
metrics_agent/       # same pattern (sa-metrics)
remediation_agent/   # same pattern (sa-remediation), with confirmation on risky tools
incident_triage_agent/  # root agent using RemoteA2aAgent + ID-token auth (sa-triage)
  agent.py  auth.py  Dockerfile  requirements.txt
docs/negative-tests.md
PLAN.md  DECISIONS.md  README.md  .env  .gitignore
```

Each agent is a self-contained folder and its own Cloud Run service, so there is no shared code (this mimics separate teams).

## Identities

| Service account | Used by | Roles |
|---|---|---|
| `sa-demoapp` | demo app | default log writing |
| `sa-logs` | logs agent | `logging.viewer`, `aiplatform.user` |
| `sa-metrics` | metrics agent | `monitoring.viewer`, `aiplatform.user` |
| `sa-remediation` | remediation agent | `run.developer` on demo-app only, `iam.serviceAccountUser` on `sa-demoapp`, `aiplatform.user` |
| `sa-triage` | incident_triage_agent | `aiplatform.user`, `run.invoker` on each remote agent |

## Phases

1. **Project and identities**: set project, enable APIs (run, aiplatform, logging, monitoring, artifactregistry, cloudbuild), create the 5 service accounts and bind roles.
2. **Demo app**: small web app with endpoints that fail on purpose (4 faults), deploy as `demo-app` with `sa-demoapp`, add a traffic script and a 5xx alert policy.
3. **Logs agent**: build locally with `adk web`, then expose it over A2A (`to_a2a`), deploy privately (`--no-allow-unauthenticated`), and grant invoker to `sa-triage` only.
4. **Triage agent with ID-token auth**: `RemoteA2aAgent` pointing at the logs agent card, with an httpx auth hook that fetches a fresh ID token per request. Test locally by impersonating `sa-triage`.
5. **Metrics agent**: repeat the phase 3 pattern and add it to the triage agent.
6. **Remediation agent**: rollback or traffic-shift tools behind a confirmation step, with scoped permissions.
7. **Deploy the triage agent** to Cloud Run as `sa-triage`. Later, optionally move it to Agent Engine.
8. **Negative tests and audit**: see below.

## Negative tests (the main learning payoff)

1. Call logs-agent with no token: 403.
2. Call it as your own user or another service account: 403.
3. Ask the logs agent to deploy a revision: permission denied.
4. Remediation rollback without approval: blocked by confirmation.
5. Cloud Audit Logs show the correct service account per action.

## Schedule

| Day | Goal |
|---|---|
| 1 | Project, APIs, service accounts, role bindings |
| 2 | Demo app, traffic script, alert, one visible fault |
| 3 | Logs agent local, then private on Cloud Run |
| 4 | Triage agent calling logs agent with ID-token auth |
| 5 | Metrics agent |
| 6 | Remediation agent with approval and scoped IAM |
| 7 | Negative tests, audit logs, evaluate the four faults |

## Later upgrades

- Agent Engine for the triage agent (check custom service account support).
- Separate GCP projects per agent (cross-project IAM).
- GitHub Actions with Workload Identity Federation for deploys.

## Notes

- Model location is `global` while Cloud Run uses `us-central1`; keep these as separate env vars.
- Check the current ADK docs for the A2A server (`to_a2a`) and `RemoteA2aAgent` client injection, since they change between versions.

