.PHONY: up down logs restart test shell clean help

help:
	@echo "make up|down|logs|restart|test|shell|clean"

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

restart:
	docker compose restart

test:
	docker compose run --rm -v $(CURDIR)/tests:/srv/app/tests:ro -e EPSILON_DB=/tmp/test.db app pytest -q -p no:cacheprovider

shell:
	docker compose exec app sh

clean:
	docker compose down -v
