FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Keep the package name so relative imports work; ADK serves the folder as an app.
COPY . /app/incident_triage_agent
ENV PORT=8080
CMD ["sh", "-c", "adk api_server --host 0.0.0.0 --port ${PORT} /app"]
