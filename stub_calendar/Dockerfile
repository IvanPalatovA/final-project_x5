FROM python:3.12.7-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --system stubgroup && useradd --system --gid stubgroup --create-home stubuser \
    && pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.34.0 pydantic==2.10.4

COPY --chown=stubuser:stubgroup stub_calendar ./stub_calendar

USER stubuser

EXPOSE 9000

CMD ["uvicorn", "stub_calendar.main:app", "--host", "0.0.0.0", "--port", "9000"]

