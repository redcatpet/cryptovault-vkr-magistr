# Архитектура платформы CryptoVault

Документ описывает архитектурные решения, принятые при разработке платформы
управления криптовалютными активами (B2C) в рамках ВКР.

## 1. Уровни системы

### 1.1. Представление (Presentation)

SPA на **React 18 + TypeScript**, собирается Vite и раздаётся контейнером
Nginx, который же проксирует запросы `/api/*` на backend-сервис. Состояние
сервера управляется **TanStack Query** (автоматическое кеширование, инвалидация
и рефетч при мутациях), токены авторизации хранятся в localStorage через
**Zustand + persist**. Визуализации построены на **Recharts**, стили — через
**Tailwind CSS** с тёмной «крипто-темой».

### 1.2. Прикладной уровень (Application)

**FastAPI** с асинхронным стеком:

- Маршруты (`app/api/v1/routes`) — тонкие, содержат только DTO и делегируют
  бизнес-логику.
- Сервисы (`app/services`) — вся бизнес-логика, работа с сессией БД и
  внешними клиентами.
- Зависимости (`app/core/deps.py`) — извлечение текущего пользователя из JWT.
- Фоновые задачи (`app/workers`) — APScheduler запускает периодический чек
  алертов и прогрев кэша котировок.

### 1.3. Интеграции

Клиент **CoinGecko** реализован с учётом ограничений публичного тарифа:

- Все ответы кэшируются в **Redis** с настраиваемым TTL (по умолчанию 60 с).
- Исторические данные кэшируются дольше (×5 — ×10).
- Автоматические ретраи при сетевых сбоях и 5xx через **tenacity**.
- Обработка 429 (rate-limit) — переход в режим ожидания с экспоненциальным
  бэкоффом.

### 1.4. Данные

**PostgreSQL 16** как основное транзакционное хранилище:

- `users` — профиль + аутентификация.
- `portfolios` — портфели пользователя.
- `holdings` — агрегированные позиции (производное от `transactions`).
- `transactions` — история операций (BUY/SELL/TRANSFER_IN/TRANSFER_OUT).
- `alerts` — ценовые алерты.
- `watchlist_items` — список наблюдения.

Все ключевые поля индексированы. ORM — **SQLAlchemy 2** с асинхронным
драйвером `asyncpg`. Миграции — **Alembic** с синхронным psycopg2.

**Redis 7** используется под:

- Кэш HTTP-ответов CoinGecko (ключ: `coingecko:<path>?<params>`).
- В перспективе — sliding-window rate-limit и pub/sub уведомлений.

## 2. Поток данных: открытие портфеля

```
Пользователь жмёт «Портфель X»
        │
        ▼
React: useQuery(['portfolio', X, 'summary'])
        │
        ▼
GET /api/v1/portfolios/X/summary  (JWT)
        │
        ▼
FastAPI Route ─▶ portfolio_service.build_summary
        │
        ├── SELECT holdings WHERE portfolio_id = X
        │
        ├── CoinGeckoClient.list_coins_markets(ids=...)
        │       │
        │       ├── Redis GET coingecko:/coins/markets?...
        │       │    └─ HIT → вернуть
        │       │    └─ MISS ↓
        │       ├── httpx GET api.coingecko.com/...
        │       └── Redis SETEX 60 sec
        │
        └── сложить market_value, посчитать PnL и доли
                │
                ▼
React получает PortfolioSummary, рендерит таблицу и пончик-диаграмму
```

## 3. Пересчёт холдингов

При создании/удалении транзакции сервис портфеля **не мутирует** холдинг
инкрементально, а заново агрегирует все транзакции по монете внутри портфеля
(`_recompute_holding`). Алгоритм:

1. Загружаем все транзакции по паре (`portfolio_id`, `coin_id`).
2. Для каждой:
   - `BUY` / `TRANSFER_IN` — увеличиваем `quantity` и `total_cost` на `q·p`.
   - `SELL` / `TRANSFER_OUT` — уменьшаем `quantity`, а `total_cost`
     уменьшается пропорционально средней цене (метод средней стоимости).
3. Если итоговое количество ≤ 0 — удаляем холдинг.
4. Пересчитываем `avg_buy_price = total_cost / quantity`.

Это устойчиво к произвольному порядку операций и позволяет безопасно удалять
транзакции задним числом.

## 4. Безопасность

- **bcrypt**, cost 12 (настраиваемо через `BCRYPT_ROUNDS`).
- **JWT HS256**, токены разделены на access/refresh по полю `type`.
- `OAuth2PasswordBearer` на всех защищённых эндпоинтах.
- **Pydantic v2** — все входные данные проходят валидацию до сервисного слоя.
- **CORS whitelist** с явным списком origin'ов (берётся из переменной
  окружения `CORS_ORIGINS`).
- Взаимодействие с CoinGecko только на чтение; пользовательские данные не
  передаются наружу.
- Healthcheck'и на `/health` (liveness) и `/ready` (readiness — проверяет БД
  и Redis).

## 5. Наблюдаемость

Платформа оснащена production-grade стеком мониторинга.

### Три столпа observability (реализованы два)

| Столп | Реализация |
|-------|-----------|
| **Metrics** | `prometheus-fastapi-instrumentator` + custom `prometheus_client` счётчики/гистограммы в `app/core/metrics.py`. Экспорт — `GET /metrics`. |
| **Logs** | `structlog`: JSON-рендерер в prod, console-рендерер в dev. Все фоновые задачи логируют события (`alerts.triggered`, `coingecko.rate_limited`). |
| **Traces** | Roadmap: OpenTelemetry + Jaeger (не реализовано в MVP). |

### Prometheus

Скрейпит `/metrics` каждые 15 секунд, хранит 15 дней истории в TSDB на
persistent volume. Конфиг — `monitoring/prometheus.yml`.

### Grafana

Дашборд `monitoring/grafana/dashboards/cryptovault.json` подхватывается
автоматически через provisioning. 12 панелей покрывают:

- **SLI (Service Level Indicators)**: request rate, error rate, latency
  percentiles p50/p95/p99.
- **External dependencies**: CoinGecko-вызовы по статусу, cache-hit ratio,
  длительность upstream-запросов.
- **Business metrics**: login-попытки по результату, типы транзакций,
  сработавшие алерты, новые регистрации.

### Что это даёт для защиты ВКР

На вопрос «как оператор узнает об инциденте?» ответ теперь не «посмотрит
логи вручную», а:
1. Prometheus видит `rate(http_requests_total{status="5xx"}[1m]) > 0.05`.
2. AlertManager (roadmap) отправляет push в Slack/Telegram.
3. Дежурный открывает Grafana → видит всплеск 5xx на конкретном endpoint
   → проверяет `coingecko_api_requests_total{status="429"}` → понимает,
   что CoinGecko rate-limited запросы → проверяет `coingecko_cache_total`
   → видит, что cache-hit упал до 20% → причина найдена, MTTR ≈ 2 минуты.

## 6. Масштабирование (roadmap)

- **Горизонталь**: API stateless — можно масштабировать N репликами за
  load-balancer'ом; Redis и PostgreSQL остаются общими.
- **Вертикаль**: пул соединений `asyncpg` + `pool_pre_ping=True`; размер пула
  настраивается.
- **Асинхронность тяжёлых задач**: текущий APScheduler можно заменить на
  **RabbitMQ / Kafka + Celery/Arq** — CoinGecko-чарты для аналитики будут
  считаться офлайн и публиковаться через pub/sub.
- **CDN / edge-кэш**: статические ассеты фронтенда отдать через CDN.
- **WebSocket**: добавить подписку на биржевые потоки (Binance spot ticker)
  для real-time котировок.
