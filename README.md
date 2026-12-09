# Agent-google

ADK-based support agent.

## Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

## Run locally
```powershell
adk web agents
```

## Test
```powershell
pytest tests
```

## Deploy
- Cloud Run: `.\deploy\deploy_cloud_run.ps1 -Project <id> -ServiceAccount <sa>`
- Agent Engine: `python deploy\deploy_agent_engine.py`
