FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock* ./
COPY src ./src

RUN uv pip install --system --no-cache .

EXPOSE 8000

CMD ["uvicorn", "dmai_agent.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
