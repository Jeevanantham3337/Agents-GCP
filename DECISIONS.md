# Decision Log

A running record of project decisions. Newest entries are at the bottom.

| # | Date | Topic | Decision | Reason |
| --- | --- | --- | --- | --- |
| 1 | 2026-12-09 | Framework | Use ADK to build agents. | Open-source framework for agent logic, tools and multi-agent orchestration. |
| 2 | 2026-12-09 | Hosting | Cloud Run is the host. Agent Engine is optional. | Cloud Run gives control over API, auth, networking and cost. Agent Engine gives managed sessions and less operations work. |
| 3 | 2026-12-09 | Model setting | The model name is set through an environment variable, and the assistant does not change it. | The owner chooses the model. |
| 4 | 2026-12-09 | Model location | The model is served only in the `global` location, while Cloud Run stays in a regional location. | Generation returned 404 in a regional location even though the model lookup succeeded. |
| 5 | 2026-12-09 | Environment loading | Agents load the root `.env` with `override=False`. | ADK loads `.env` only from the agent folder, so settings were ignored. |
| 6 | 2026-12-09 | Git ignore | Local session databases and `.adk/` are ignored by git. | Sessions hold conversation data and must not be committed. |
| 7 | 2026-12-09 | CI/CD | Use GitHub Actions, not Vertex AI Pipelines or Cloud Build. | The repo is on GitHub. Vertex AI Pipelines is for ML workflows, not app deploys. |
| 8 | 2026-12-09 | CI/CD design | Plan a `ci.yml` (tests on pull request) and a `deploy.yml` (deploy on push to `main`), authenticating with Workload Identity Federation and using `paths:` filters. | Avoids service account keys and redeploys only changed services. |
| 9 | 2026-12-10 | Project direction | Learning project for A2A and remote agents: a coordinator plus private logs, metrics and remediation agents, each with its own service account and Cloud Run service. | Learn A2A, remote agents and Cloud Run deployment, with IAM boundaries that simulate separate teams. |
| 10 | 2026-12-10 | Cleanup | Removed the single-runtime support agent layout. Each agent has its own folder and Dockerfile. | The old layout did not fit the multi-service design. |
| 11 | 2026-12-10 | Naming | The coordinator is `incident_triage_agent`, with service account `sa-triage`. | Clearer naming. |
| 12 | 2026-12-10 | Remote auth | Only the triage agent has auth code, an httpx hook that attaches Cloud Run ID tokens. Specialists are private servers protected by IAM `run.invoker`. | Only the caller needs to present a token. |
| 13 | 2026-12-10 | Triage agent role | The triage agent is an A2A client only. It is not an A2A server and needs no public host setting. | Specialists are the only A2A servers. |
| 14 | 2026-12-11 | Metrics latency | Latency percentiles (p50, p95, p99) are computed by merging the request latency histogram buckets over the time window. | The metric is a distribution. Reading single values returned nothing. Results are interpolated estimates. |
| 15 | 2026-12-11 | Remote agent wiring | The triage agent wraps remote agents in `AgentTool` under `tools=`, not `sub_agents`. | `sub_agents` transfers control, so only one specialist answers per turn. `AgentTool` lets the coordinator call several and combine results. |
| 16 | 2026-12-11 | Local auth | Local runs impersonate the triage service account. | Remote calls are real HTTPS to private services, and impersonation tests the real permissions. |
| 17 | 2026-12-11 | Approval gate | The rollback approval lives in the triage agent. `rollback_demo_app` is a local tool with `require_confirmation=True` that calls the remediation agent. | A confirmation raised inside a remote A2A agent did not reach the user through `AgentTool`, so the rollback never ran. Known gap: callers with direct invoker access skip the gate. A signed approval token is a later option. |
| 18 | 2026-12-11 | Remediation role | The remediation agent proposes (`rollback`, `none` or `investigate`) and executes only on an explicit rollback request. Its tools refuse targets that are not ready, marked bad, newer than the serving revision, or already serving 100%. | A tool cannot judge whether a rollback is the right fix. The agent judges and code enforces safety. A bug present in every revision gets `none`. |
| 19 | 2026-12-11 | Rollback wait | The rollback polls the service instead of waiting on the Cloud Run operation. | Waiting on the operation needs a broader permission. The rollback had succeeded while the agent reported failure. Polling avoids granting that permission. |
| 20 | 2026-12-11 | Redeploy env vars | Redeploy without `--set-env-vars`, or use `--update-env-vars`. The remediation service account also gets read access to the source-deploy image repository only. | `--set-env-vars` replaced all variables and removed the public host setting. A rollback sends the whole service, so Cloud Run checks image read access for the caller. |

## Open items

- [ ] Negative tests (Phase 8), recorded in `docs/negative-tests.md`.
- [ ] Enable Data Access audit logs and confirm service account attribution.
- [ ] Confirm the approval prompt works on Cloud Run.
- [ ] Add a search filter to the logs tool so unrelated errors are not returned.
- [ ] Add `pytest` tests for the rollback guards and the service name check.
- [ ] Set up Workload Identity Federation and GitHub Actions, starting with the logs agent.
