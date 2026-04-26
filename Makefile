# Makefile — NorthLedger developer shortcuts
.PHONY: help up down logs backend-shell generate-keys migrate migrate-generate lint test

help:
	@echo "NorthLedger Dev Commands"
	@echo "  make up                      — Start all services (docker-compose)"
	@echo "  make down                    — Stop all services"
	@echo "  make logs                    — Tail all logs"
	@echo "  make backend-shell           — Open shell in backend container"
	@echo "  make generate-keys           — Generate RS256 key pair for JWT"
	@echo "  make migrate                 — Run Alembic migrations (upgrade head)"
	@echo "  make migrate-generate m=MSG  — Autogenerate a new migration (provide m=<message>)"
	@echo "  make lint                    — Run ruff + mypy"
	@echo "  make test                    — Run pytest with coverage"

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

backend-shell:
	docker compose exec backend bash

generate-keys:
	mkdir -p backend/keys
	openssl genrsa -out backend/keys/private.pem 2048
	openssl rsa -in backend/keys/private.pem -pubout -out backend/keys/public.pem
	@echo "Keys generated in backend/keys/ — do NOT commit these files"

migrate:
	docker compose exec backend alembic upgrade head

migrate-generate:
	docker compose exec backend alembic revision --autogenerate -m "$(m)"

lint:
	cd backend && ruff check . && ruff format --check . && mypy app

test:
	cd backend && pytest --cov=app --cov-report=term-missing

