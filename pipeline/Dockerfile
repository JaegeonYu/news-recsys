# collector, (나중에) embedding worker, event consumer가 함께 쓰는 이미지. 실행 명령만 다르다.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install . && useradd --system --uid 10001 app
USER app

CMD ["python", "-m", "pipeline.collector", "schedule"]
