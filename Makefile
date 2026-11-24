.PHONY: up down logs restart test shell clean reseed help

help:
	@echo "make up|down|logs|restart|test|shell|clean|reseed"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

restart:
	docker compose restart

test:
	docker compose run --rm -v $(CURDIR)/tests:/srv/app/tests:ro -v $(CURDIR)/requirements-dev.txt:/srv/app/requirements-dev.txt:ro -e EPSILON_DB=/tmp/test.db -e PIP_NO_CACHE_DIR=1 -e PIP_ROOT_USER_ACTION=ignore app sh -c "pip install --user -q -r requirements-dev.txt && python -m pytest -q -p no:cacheprovider"

shell:
	docker compose exec app sh

clean:
	docker compose down -v

reseed:
	docker compose run --rm --build app sh -c 'python seed.py --db "$$EPSILON_DB"'
	docker compose restart
