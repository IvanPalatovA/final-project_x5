# Сервис бронирования переговорок

Backend-сервис на FastAPI + PostgreSQL (SQLAlchemy 2.x async, `asyncpg`, Alembic) для бронирования переговорных комнат с идемпотентным созданием броней, проверкой производственного календаря, фоновой отменой неподтверждённых броней и индивидуальным расширением **«Оборудование переговорок»**.

## Архитектура

Код разделён на три слоя:
- `src/routers/` — HTTP-маршрутизация, валидация параметров и сериализация ответов; без прямых обращений к БД или внешним сервисам.
- `src/services/` — бизнес-логика, транзакционные границы (`UnitOfWork`), доменные исключения.
- `src/repositories/` — изолированные запросы к PostgreSQL через `AsyncSession` без `commit()` внутри методов.

Дополнительно:
- `src/clients/calendar.py` — асинхронный клиент производственного календаря (`httpx.AsyncClient` в `lifespan`, раздельные таймауты, retry с экспоненциальной задержкой + jitter на сетевые ошибки и 5xx, без retry на 4xx, in-memory кэш по дате, fallback на пн–пт с `calendar_data_stale = true`).
- `src/tasks/bookings.py` — фоновая задача автоотмены неподтверждённых `pending`-броней старше 15 минут и перевода прошедших `confirmed`-броней во внутренний статус `finished`.
- `src/exceptions.py` — единый маппер доменных исключений и ошибок валидации в `ErrorResponse` без утечки внутренних деталей.

## Индивидуальное расширение: Оборудование переговорок

Добавлены таблицы `equipment` и `resource_equipment` (миграция `alembic/versions/0002_equipment_extension.py`) и эндпоинты в `openapi.yaml`:
- `GET /api/v1/equipment` — список типов оборудования.
- `POST /api/v1/equipment` — создание оборудования (только `admin`).
- `DELETE /api/v1/equipment/{equipment_id}` — удаление оборудования (только `admin`; `409 EQUIPMENT_IN_USE`, если привязано к переговорке с активными будущими бронями).
- `GET /api/v1/equipment/resources` — фильтрация переговорок по кодам оборудования (`?code=projector&code=vks`), активности и минимальной вместимости.
- `GET /api/v1/resources/{resource_id}/equipment` — оборудование переговорки.
- `POST /api/v1/resources/{resource_id}/equipment` — привязка оборудования к переговорке (только `admin`; `409 EQUIPMENT_ALREADY_ASSIGNED` при дубле).
- `DELETE /api/v1/resources/{resource_id}/equipment/{equipment_id}` — отвязка оборудования (только `admin`; `409 EQUIPMENT_IN_USE`, если у переговорки есть активные будущие брони).

## Быстрый старт (Docker Compose)

```bash
cp .env.example .env
docker compose up -d --build
```

При старте контейнера `app` автоматически применяются миграции (`alembic upgrade head`) и создаются начальные пользователи (`python -m src.db.seed`):
- `alice` / `alice-secret` (`user`)
- `bob` / `bob-secret` (`user`)
- `admin` / `admin-secret` (`admin`)

Сервис доступен по адресу `http://localhost:8000/api/v1`, OpenAPI UI — `http://localhost:8000/docs`.

## Запуск тестов

### 1. Приёмочные тесты (против запущенного Docker Compose)

```bash
BASE_URL=http://localhost:8000/api/v1 \
CALENDAR_STUB_URL=http://localhost:9000 \
pytest tests/acceptance -v
```

### 2. Собственные модульные/интеграционные тесты (без доступа в интернет)

```bash
pytest tests/unit -v
```

## Принятые решения

Подробный разбор неоднозначностей домена, архитектурных компромиссов и сознательных упрощений зафиксирован в [DECISIONS.md](DECISIONS.md).

