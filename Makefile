PY ?= python
.PHONY: install dev lint test build run docker docker-build

install:
	$(PY) -m pip install -r requirements-dev.txt
	cd frontend && npm install

lint:
	ruff check backend

test:
	$(PY) -m pytest backend/tests -q

fmt:
	ruff check --fix backend

dev:
	cd frontend && npm run dev

build:
	cd frontend && npm run build

run:
	$(PY) -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload

docker-build:
	docker build -t kaoqysms:v0.1.0 .

docker:
	docker compose up -d
