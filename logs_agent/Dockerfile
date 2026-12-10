FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Keep the package name so relative imports work.
COPY . /app/logs_agent
ENV PORT=8080
CMD ["sh", "-c", "uvicorn logs_agent.main:a2a_app --host 0.0.0.0 --port ${PORT}"]
