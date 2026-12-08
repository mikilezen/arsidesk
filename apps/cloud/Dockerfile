FROM python:3.15-slim
WORKDIR /app
COPY apps/cloud/pyproject.toml .
COPY apps/cloud/src ./src
RUN pip install --no-cache-dir .
CMD ["uvicorn", "arsidesk_cloud.main:app", "--host", "0.0.0.0", "--port", "8000"]