# Agent-google

Learning project: A2A, remote agents and GCP agent deployment with ADK.
A coordinator calls private remote agents (logs, metrics, remediation) on Cloud Run, each with its own service account.

See PLAN.md for the plan and DECISIONS.md for the decision log.

## Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
