# CryptoVault — платформа управления криптовалютными активами (B2C)

Программный продукт, разработанный в рамках выпускной квалификационной
работы магистра по направлению **09.04.03 «Прикладная информатика»**
(профиль «Управление IT-продуктами в сфере финансовых технологий»,
Финансовый университет при Правительстве РФ).

**Тема ВКР:** Разработка платформы управления криптовалютными активами
(B2C).

Платформа объединяет функции учёта и аналитики криптовалютного
портфеля для розничного непрофессионального инвестора и реализует
**персонализированный механизм рекомендаций по структуре портфеля** —
элемент научной новизны работы (полностью раскрыт в тексте ВКР).

---

## Научная новизна

Метод формирования персонализированных рекомендаций по структуре
криптопортфеля непрофессионального B2C-инвестора, состоящий из трёх
компонентов:

1. **Риск-профилирование** через анкету из 7 вопросов, адаптированную
   из методики Банка России по тестированию неквалифицированных
   инвесторов (Положение № 706-П, ст. 3.1 ФЗ № 39-ФЗ).
2. **Кластеризация криптоактивов** методом k-means по трём признакам
   (волатильность за 30 дней, $\log_{10}$ рыночной капитализации,
   корреляция с BTC за 90 дней) с присвоением человекочитаемых меток
   stablecoins / blue_chip / mid_cap / high_risk.
3. **Сопоставление профиля и кластеров** через L1-норму отклонения
   текущей структуры портфеля от целевой и формирование конкретных
   action items по ребалансировке.

Полное описание (постановка задачи, банковская практика, формулы,
псевдокод, ограничения, источники) — в тексте ВКР.

---

## Технологический стек

| Слой | Технология |
|------|-----------|
| Backend | Python 3.11, FastAPI, SQLAlchemy 2 (async), Alembic |
| Validation | Pydantic v2 |
| ML / clustering | numpy, pandas, scikit-learn (KMeans, StandardScaler) |
| Storage | PostgreSQL 16 (prod) / SQLite (dev), Redis 7 / fakeredis (dev) |
| External | CoinGecko REST API с Redis-кэшем + stale-while-revalidate |
| Auth | bcrypt + JWT + HttpOnly refresh cookie + 2FA TOTP (RFC 6238) |
| Frontend | React 18, TypeScript, Vite, TanStack Query, Tailwind, Recharts |
| Background | APScheduler (alerts, кэш-warmup, кластеризация) |
| Observability | Prometheus + Grafana (12-панельный дашборд) |
| Infra | Docker Compose, Nginx (SPA + reverse-proxy) |

---

## Быстрый старт

### Windows — один клик

| Файл | Что делает |
|------|-----------|
| `setup.bat` | Разовая установка зависимостей и `backend/.env` |
| `start.bat` | Запуск backend + frontend в отдельных консолях + открытие браузера |
| `stop.bat` | Остановка процессов на 8000 и 5173 |
| `reset-demo.bat` | Пересоздание демо-аккаунта с портфелем и алертами |

```
setup.bat       # один раз
start.bat       # каждый раз
```

### Docker Compose

```bash
cp .env.example .env
make up          # postgres + redis + api + web + prometheus + grafana
```

URL'ы после старта:

- Фронтенд:    http://localhost
- API:         http://localhost:8000
- Swagger:     http://localhost:8000/docs
- Grafana:     http://localhost:3000 (admin/admin)
- Prometheus:  http://localhost:9090

---

## REST API

### Аутентификация и пользователь
| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/api/v1/auth/register` | Регистрация |
| POST | `/api/v1/auth/login` | Вход (возвращает токены или `2fa_required`) |
| POST | `/api/v1/auth/login/2fa` | Шаг 2 при включённом 2FA |
| POST | `/api/v1/auth/refresh` | Обновление токена через HttpOnly-cookie |
| POST | `/api/v1/auth/logout` | Выход + bump `token_version` |
| GET / PATCH | `/api/v1/users/me` | Профиль пользователя |

### Портфели и транзакции
| Метод | Путь | Описание |
|-------|------|----------|
| GET / POST / PATCH / DELETE | `/api/v1/portfolios` | CRUD портфелей |
| GET | `/api/v1/portfolios/{id}/summary` | Текущая стоимость и P&L |
| POST / DELETE | `/api/v1/portfolios/{id}/transactions` | Транзакции |

### Рынок, watchlist, алерты
| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/api/v1/market/coins` | Топ монет с пагинацией (CoinGecko + Redis) |
| GET | `/api/v1/market/coins/{id}` | Детали монеты в выбранной валюте |
| GET | `/api/v1/market/coins/{id}/history` | Исторический график |
| GET / POST / DELETE | `/api/v1/watchlist` | Список наблюдения |
| GET / POST / PATCH / DELETE | `/api/v1/alerts` | Ценовые алерты |

### Аналитика
| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/api/v1/analytics/portfolios/{id}` | Доходность / σ / Sharpe / MDD / корреляция |

### Научная новизна (новые в текущем релизе)
| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/api/v1/risk-profile/questions` | Вопросы анкеты (7 шт.) |
| POST | `/api/v1/risk-profile` | Принять ответы, рассчитать и сохранить профиль |
| GET | `/api/v1/risk-profile` | Текущий профиль пользователя |
| GET | `/api/v1/clusters` | Кластерные назначения по всем монетам |
| GET | `/api/v1/clusters/{coin_id}` | Кластер конкретной монеты |
| GET | `/api/v1/portfolios/{id}/recommendation` | Целевая структура + текущая + отклонения + actions |

Полная интерактивная документация — `http://localhost:8000/docs`.

---

## Структура репозитория

```
crypto-platform/
├── backend/
│   ├── app/
│   │   ├── api/v1/routes/   auth · users · market · portfolio · analytics
│   │   │                     alerts · watchlist · risk_profile · clusters · dev
│   │   ├── core/            config · security · deps · logging · metrics
│   │   ├── db/              session · base · redis
│   │   ├── models/          + risk_profile · asset_cluster
│   │   ├── schemas/         Pydantic DTO
│   │   ├── services/        + risk_profiling · asset_clustering
│   │   │                       · portfolio_recommendation
│   │   ├── integrations/    coingecko (cache + stale + backoff)
│   │   ├── workers/         scheduler (alerts + warmup + clustering)
│   │   └── main.py
│   ├── alembic/versions/    0001..0005 миграции
│   └── tests/               36 unit-тестов
├── frontend/src/
│   ├── pages/               + RiskProfile · PortfolioRecommendation
│   ├── components/          Layout · ProtectedRoute · TwoFactorSection ·
│   │                        StatCard
│   ├── api/                 + riskProfile · recommendation
│   ├── store/               Zustand (auth)
│   └── lib/
├── monitoring/              Prometheus + Grafana provisioning
├── scripts/seed_demo.py     Демо-данные через REST
├── docker-compose.yml
├── start.bat / stop.bat / setup.bat / reset-demo.bat
└── README.md
```

---

## Тестирование

```bash
cd backend
pytest -q
```

Покрытие на момент сдачи:

| Файл | Что покрывается | Тестов |
|------|-----------------|--------|
| `test_security.py` | bcrypt, JWT, tampering | 4 |
| `test_analytics_math.py` | returns, std, Pearson, MDD, mean | 6 |
| `test_risk_profiling.py` | банды, граничные случаи, валидация | 9 |
| `test_asset_clustering.py` | признаки, label_clusters, end-to-end на синтетике | 11 |
| `test_portfolio_recommendation.py` | 3 канонических сценария + edge cases | 6 |
| **Итого** | | **36** |

E2E smoke-тесты лежат в `backend/tests/smoke.py` и `smoke_v2.py` —
требуют поднятый backend.

---

## Наблюдаемость (Prometheus + Grafana)

В Docker-среде backend выставляет `/metrics`, Prometheus скрейпит раз
в 15 секунд, Grafana подгружает дашборд из 12 панелей через
provisioning.

Кастомные доменные метрики (см. `app/core/metrics.py`):

```
coingecko_api_requests_total{endpoint, status}
coingecko_cache_total{outcome}
coingecko_api_request_duration_seconds
login_attempts_total{outcome}
twofa_verifications_total{outcome}
users_registered_total
portfolio_operations_total{operation}
transactions_recorded_total{tx_type}
alerts_triggered_total
alert_worker_run_duration_seconds
emails_sent_total{kind, mode, outcome}
app_info{version, env}
```

Подробности — раздел «Наблюдаемость» в `docs/ARCHITECTURE.md`.

---

## Безопасность

- bcrypt (cost 12) для хранения паролей
- JWT (HS256), access 30 мин / refresh 7 дней; `token_version` в
  payload, при `change_password`/`reset_password`/`logout` версия
  инкрементируется → все старые токены автоматически отклоняются
- Refresh-токен в **HttpOnly cookie** (защита от XSS-кражи)
- Timing-safe `authenticate` (нет утечки по времени)
- Rate-limiting на `/auth/login` (Redis sliding window)
- 2FA: TOTP (RFC 6238) + 10 одноразовых recovery-кодов
- TOTP-секреты зашифрованы в БД (Fernet AES-128 + HMAC-SHA256)
- Email-верификация + password reset с одноразовыми токенами
- CSP / X-Frame-Options / Referrer-Policy в Nginx
- Backend Dockerfile multi-stage + non-root user

---

## Лицензия

Учебный проект, разработан в рамках ВКР. Не является финансовой
рекомендацией — данные носят информационный характер.
