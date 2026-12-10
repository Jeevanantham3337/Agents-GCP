# Decision Log

Running record of decisions, resolutions and open items from the project conversation.
Newest entries go at the bottom of each section.

## Decisions

| # | Date | Topic | Decision | Reason |
|---|------|-------|----------|--------|
| 1 | 2026-12-09 | Framework | Use **ADK** to build agents. | Open-source framework for agent logic, tools and multi-agent orchestration. |
| 2 | 2026-12-09 | Hosting | **Cloud Run** is a valid host. **Agent Engine** is optional. | Cloud Run gives control over the API, auth, networking and cost. Agent Engine gives managed sessions and less operations work. |
| 3 | 2026-12-09 | Project layout | Scaffolded `agents/support_agent`, `app`, `factory`, `deploy`, `tests`, `Dockerfile`. | Standard ADK layout, with Cloud Run and runtime-factory layers. |
| 4 | 2026-12-09 | Agent topology | One runtime with one `root_agent` and two sub-agents (`billing_agent`, `technical_agent`). | Sub-agents run inside the same process. They are not separate deployments. |
| 5 | 2026-12-09 | Skills and MCP | Skills are Python functions in `tools/`. MCP lives in `mcp_tools/` (named to avoid clashing with the `mcp` package). MCP is enabled only when `MCP_SERVER_URL` is set. | ADK treats both as tools attached to an agent. |
| 6 | 2026-12-09 | Sessions | Default is in-memory. For Cloud Run, set `SESSION_SERVICE_URI` (Postgres or `agentengine://<ID>`). | In-memory sessions are lost on instance restart or scale-out. |
| 7 | 2026-12-09 | CI/CD | Use **GitHub Actions**, not Vertex AI Pipelines or Cloud Build. | The repo is on GitHub. Vertex AI Pipelines is for ML workflows, not app deploys. |
| 8 | 2026-12-09 | CI/CD design | Planned `ci.yml` (pytest on pull request) and `deploy.yml` (deploy on push to `main`), authenticating with Workload Identity Federation and using `paths:` filters. | Avoids service account keys and redeploys only when relevant files change. |
| 9 | 2026-12-09 | `STAGING_BUCKET` | Only needed for Agent Engine deploys. Leave the placeholder for now. | Cloud Run and local runs don't use it. |
| 10 | 2026-12-09 | Model setting | `AGENT_MODEL` in `.env` is owned by the user and must not be changed by the assistant. | Explicit user instruction. |
| 11 | 2026-12-09 | Model availability | Added `list_models()` and `is_model_available()` in `config.py`, with a startup check. A failed check (no credentials or network) only warns. `VALIDATE_MODEL=false` skips the check. | Catch a wrong model or location early without blocking startup on connectivity problems. |
| 12 | 2026-12-09 | Documentation | The assistant updates this file after each conversation decision or resolution. | Explicit user instruction. |
| 13 | 2026-12-09 | `.env` loading | `config.py` loads the project-root `.env` with `python-dotenv` (`override=False`). | ADK only loads `.env` from `agents/support_agent/`, so `AGENT_MODEL` was ignored and the default was used. |
| 14 | 2026-12-09 | Default model | Fallback model changed from `gemini-2.0-flash` to `gemini-2.5-flash` in `config.py` and `factory/builder.py`. | `gemini-2.0-flash` returns 404 in all tested locations. |
| 15 | 2026-12-09 | Model check tooling | Added `deploy/check_models.py` to test model availability across locations. | Quick way to diagnose "model not found". |
| 16 | 2026-12-09 | Model location | Set `GOOGLE_CLOUD_LOCATION=global` in `.env`. `AGENT_MODEL` unchanged. Added `deploy/probe_models.py`, which does a real generation call. | `gemini-3.5-flash-lite` generates only in `global`. In `us-central1`, `models.get` succeeded but generation returned 404. `check_models.py` is therefore not reliable on its own. |
| 17 | 2026-12-09 | Git ignore | Added `.adk/`, `*.db`, `*.sqlite`, `*.sqlite3` to `.gitignore`. | `adk web` stores local sessions in `agents/support_agent/.adk/session.db`. It holds conversation data and must not be committed. |
| 18 | 2026-12-10 | Project direction | Pivot to a learning project for A2A and remote agents: coordinator plus private logs, metrics and remediation agents, one service account and one Cloud Run service each. See `PLAN.md`. | Goal is to learn A2A, remote agents and GCP deployment, with IAM boundaries that simulate separate teams. |
| 19 | 2026-12-10 | Cleanup | Removed `agents/`, `app/`, `factory/`, `deploy/`, `tests/` and the root `Dockerfile`. Superseded decisions 3, 4 and 5. | The single-runtime support agent layout does not fit the new design. Each agent gets its own folder and Dockerfile. |
| 20 | 2026-12-10 | Naming | The coordinator is `incident_triage_agent`, and its service account is `sa-triage` (was `sa-coordinator`). | Clearer naming. Use `SA triage` in gcloud commands. |
| 21 | 2026-12-10 | Remote auth | Only the triage agent has auth code (`auth.py`, an httpx hook that attaches Cloud Run ID tokens). Specialists are private servers protected by IAM `run.invoker`. | Only the caller needs to present a token. |
| 22 | 2026-12-10 | Triage agent role | `incident_triage_agent` stays an A2A **client** (no `to_a2a`, no `PUBLIC_HOST`). It is deployed privately on Cloud Run as `sa-triage`. | Explicit user decision. Specialists are the only A2A servers. |

## Resolved issues

- `config.py` originally called `list_models(MODEL)` before defining it and compared the result to `None`. This would have raised `NameError`. Replaced with the two functions in decision 11.

- "Model not found in location" (resolved, confirmed working by the user): `gemini-3.5-flash-lite` is served only in the `global` location for project `gcp-ar-uc-1`. In `us-central1`, generation returned 404 even though `models.get` succeeded. Fix: `GOOGLE_CLOUD_LOCATION=global` in `.env` (decision 16). Separately, the root `.env` was not loaded by ADK, so `config.py` now loads it (decision 13). The `list_models`/`is_model_available` startup check was removed from `config.py` by the user and is not currently present.

## Open items

- [ ] Cloud Run and Agent Engine need a regional location (for example `us-central1`), while the model needs `global`. Decide how to set the model location separately from the deploy region before deploying.
- [ ] Create the Python environment and install `requirements.txt`.
- [ ] Authenticate with `gcloud auth application-default login`, set the project to `gcp-ar-uc-1` and enable `aiplatform.googleapis.com`.
- [x] `adk web agents` runs locally and the agent responds. `pytest tests` is not yet confirmed.
- [x] Verify that `AGENT_MODEL` (`gemini-3.5-flash-lite`) works. It does, in `global` only.
- [ ] Replace the stub tools (`create_ticket`, `search_knowledge_base`) with real integrations.
- [ ] Add eval cases to `tests/evals/support.test.json`.
- [ ] Set `SESSION_SERVICE_URI` before the Cloud Run deploy.
- [ ] Change `factory/builder.py` `run_agent` to accept a shared session service. It currently creates a new in-memory one per call.
- [ ] Write the GitHub Actions workflows and the Workload Identity Federation setup, and create an Artifact Registry repo.
- [ ] Create a staging bucket and set `STAGING_BUCKET`, only if Agent Engine is used.

## Environment reference

- GCP project: `gcp-ar-uc-1`
- Location: `us-central1`
- GitHub repo: `Jeevanantham3337/Agents-GCP` (branch `main`)
