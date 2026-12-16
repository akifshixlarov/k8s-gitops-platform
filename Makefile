.PHONY: up down logs test lint build hooks-install hooks-run hooks-update

up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f

test:
	cd app && pytest -v

lint:
	cd app && flake8 src tests

hooks-install:
	pre-commit install

hooks-run:
	pre-commit run --all-files

hooks-update:
	pre-commit autoupdate
