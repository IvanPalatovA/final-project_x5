# syntax=docker/dockerfile:1
# тоньше чем slim 
FROM python:3.12.7-alpine AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apk add --no-cache gcc musl-dev libffi-dev python3-dev

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


FROM python:3.12.7-alpine AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/local/bin:$PATH"

RUN apk add --no-cache tzdata \
    && addgroup -S appgroup \
    && adduser -S appuser -G appgroup

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --chown=appuser:appgroup alembic.ini ./
COPY --chown=appuser:appgroup alembic ./alembic
COPY --chown=appuser:appgroup src ./src
COPY --chown=appuser:appgroup openapi.yaml ./

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && python -m src.db.seed && exec uvicorn src.main:app --host 0.0.0.0 --port 8000"]
