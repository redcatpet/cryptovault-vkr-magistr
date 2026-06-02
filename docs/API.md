# REST API

Базовый URL: `http://localhost:8000/api/v1`. Защищённые эндпоинты требуют
заголовок `Authorization: Bearer <access_token>`.

Интерактивная OpenAPI-документация доступна по адресу
`http://localhost:8000/docs`.

## Аутентификация

| Метод | Путь | Описание |
| --- | --- | --- |
| POST | `/auth/register` | Регистрация клиента |
| POST | `/auth/login` | Вход |
| POST | `/auth/refresh` | Обновление токенов |
| POST | `/auth/change-password` | Смена пароля |
| POST | `/auth/password-reset/request` | Запрос сброса пароля |
| POST | `/auth/password-reset/confirm` | Подтверждение сброса |

## Клиент

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/users/me` | Текущий клиент |
| PATCH | `/users/me` | Обновить имя или валюту отображения |

## Рынок MOEX

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/market/securities?limit=` | Список ликвидных бумаг TQBR |
| GET | `/market/search?query=` | Поиск акций по тикеру или названию |
| GET | `/market/securities/{ticker}` | Карточка бумаги и текущая цена |
| GET | `/market/securities/{ticker}/history?days=` | Дневная история цены |

## Портфели

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/portfolios` | Список портфелей |
| POST | `/portfolios` | Создать портфель |
| GET | `/portfolios/{id}` | Детали портфеля |
| PATCH | `/portfolios/{id}` | Обновить имя или описание |
| DELETE | `/portfolios/{id}` | Удалить портфель |
| GET | `/portfolios/{id}/summary` | Позиции, цены, прибыль/убыток и доли |
| GET | `/portfolios/{id}/transactions` | История операций |
| POST | `/portfolios/{id}/transactions` | Записать операцию |
| DELETE | `/portfolios/{id}/transactions/{tx_id}` | Удалить операцию |
| GET | `/portfolios/{id}/recommendation` | Рекомендации по структуре портфеля |

## Аналитика портфеля

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/analytics/portfolios/{id}?window_days=30` | Стоимость портфеля во времени и расчётные метрики |

## Риск-профиль

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/risk-profile/questions` | Получить анкету |
| POST | `/risk-profile/submit` | Отправить ответы |
| GET | `/risk-profile/me` | Текущий риск-профиль |

## Риск-группы

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/risk-groups` | Риск-группы бумаг анализируемой выборки |
| GET | `/risk-groups/{ticker}` | Риск-группа отдельной бумаги из выборки |

## Алерты

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/alerts` | Список алертов |
| POST | `/alerts` | Создать алерт |
| PATCH | `/alerts/{id}` | Изменить условие или статус |
| DELETE | `/alerts/{id}` | Удалить алерт |
| GET | `/alerts/pending` | Непрочитанные сработавшие уведомления |
| POST | `/alerts/{id}/acknowledge` | Отметить уведомление прочитанным |

## Избранное

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/watchlist` | Список избранных бумаг |
| POST | `/watchlist` | Добавить бумагу |
| DELETE | `/watchlist/{id}` | Удалить бумагу |

## Системные

| Метод | Путь | Описание |
| --- | --- | --- |
| GET | `/health` | Liveness probe |
| GET | `/ready` | Readiness probe |
| GET | `/metrics` | Prometheus-метрики |
