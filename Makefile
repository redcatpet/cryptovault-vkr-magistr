SHELL := /bin/sh

.PHONY: help up down logs build rebuild ps restart migrate downgrade revision shell-api shell-db test web-dev api-dev clean

help:
	@echo "Common commands:"
	@echo "  make up          Start the full stack (postgres + redis + api + web + prometheus + grafana)"
	@echo "  make observe    Open Grafana in the browser (http://localhost:3000, admin/admin)"
	@echo "  make down        Stop all services"
	@echo "  make logs        Tail logs from all services"
	@echo "  make build       Build the Docker images"
	@echo "  make rebuild     Rebuild images from scratch"
	@echo "  make restart     Restart the API container"
	@echo "  make ps          Show running containers"
	@echo "  make migrate     Apply database migrations"
	@echo "  make downgrade   Roll back one Alembic revision"
	@echo "  make revision m='msg'  Autogenerate an Alembic migration"
	@echo "  make shell-api   Exec into the API container"
	@echo "  make shell-db    Open psql inside the postgres container"
	@echo "  make test        Run backend tests"
	@echo "  make api-dev     Run the API locally (requires local Python + deps)"
	@echo "  make web-dev     Run the frontend dev server (requires local Node)"
	@echo "  make clean       Stop stack and drop volumes"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=200

build:
	docker compose build

rebuild:
	docker compose build --no-cache

restart:
	docker compose restart api

ps:
	docker compose ps

migrate:
	docker compose exec api alembic upgrade head

downgrade:
	docker compose exec api alembic downgrade -1

revision:
	@if [ -z "$(m)" ]; then echo 'Usage: make revision m="message"'; exit 1; fi
	docker compose exec api alembic revision --autogenerate -m "$(m)"

shell-api:
	docker compose exec api bash

shell-db:
	docker compose exec postgres psql -U crypto -d crypto_platform

test:
	docker compose exec api pytest -q

api-dev:
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web-dev:
	cd frontend && npm install && npm run dev

clean:
	docker compose down -v

observe:
	@echo "Grafana:    http://localhost:3000  (admin / admin)"
	@echo "Prometheus: http://localhost:9090"
	@echo "Metrics:    http://localhost:8000/metrics"
