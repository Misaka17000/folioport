.PHONY: init prepare check up down test smoke logs upstream migrate-login migrate-storage

init:
	python3 tools/init.py

prepare:
	python3 tools/prepare.py

check: init
	python3 tools/check_networks.py
	python3 -m unittest discover -s tests -p 'test_*.py' -v

up: check prepare
	docker compose up --build --detach --wait
	@echo "Local development API"
	@docker compose port api 80

down:
	docker compose down

test: up
	python3 tests/smoke.py
	python3 tests/content.py

smoke:
	python3 tests/smoke.py
	python3 tests/content.py

logs:
	docker compose logs --tail=50

upstream:
	python3 tools/upstream.py

# For a running FolioPort database initialized before browser login was added.
migrate-login:
	docker compose exec -T db sh -ec 'MYSQL_PWD="$$MYSQL_ROOT_PASSWORD" mysql -uroot' < db/login.sql

migrate-storage:
	docker compose exec -T db sh -ec 'MYSQL_PWD="$$MYSQL_ROOT_PASSWORD" mysql -uroot' < db/storage.sql
