
SHELL := /bin/bash

TEST_DATABASE_URL := postgresql+psycopg://taskapp_test:local-test-only-password@127.0.0.1:5433/taskdb_test
TEST_REDIS_URL := redis://127.0.0.1:6380/0

.PHONY: test-stack-up test-stack-down test-db-migrate test-integration test validate

test-stack-up:
	docker compose -f compose.test.yaml up -d --pull never
	@echo "Waiting for PostgreSQL and Redis..."
	@for i in $$(seq 1 30); do \
		if docker compose -f compose.test.yaml exec -T test-db pg_isready -U taskapp_test -d taskdb_test >/dev/null 2>&1 && \
		   docker compose -f compose.test.yaml exec -T test-redis redis-cli ping 2>/dev/null | grep -q PONG; then \
			echo "Test dependencies are ready"; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	echo "ERROR: Test dependencies did not become ready"; \
	exit 1

test-stack-down:
	docker compose -f compose.test.yaml down

test-db-migrate:
	DATABASE_URL='$(TEST_DATABASE_URL)' \
	REDIS_URL='$(TEST_REDIS_URL)' \
	python -m alembic upgrade head

test-integration:
	DATABASE_URL='$(TEST_DATABASE_URL)' \
	REDIS_URL='$(TEST_REDIS_URL)' \
	python -m pytest -v

test:
	$(MAKE) test-stack-up
	$(MAKE) test-db-migrate
	$(MAKE) test-integration

validate:
	python -m compileall -q app
	$(MAKE) test
