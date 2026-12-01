FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MLFLOW_DISABLE_AGENT_HINT=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN useradd --create-home app && mkdir -p /app/state /app/mlruns && chown -R app /app
USER app

# Each service in docker-compose.yml overrides the command.
CMD ["uvicorn", "guard.app:app", "--host", "0.0.0.0", "--port", "8001"]
