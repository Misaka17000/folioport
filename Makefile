.PHONY: init prepare check up down test smoke logs upstream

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

smoke:
	python3 tests/smoke.py

logs:
	docker compose logs --tail=50

upstream:
	python3 tools/upstream.py
