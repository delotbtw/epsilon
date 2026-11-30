.PHONY: up down logs restart test shell clean reseed help prod-up prod-down prod-logs prod-reseed prod-backup prod-update

help:
	@echo "make up|down|logs|restart|test|shell|clean|reseed"
	@echo "make prod-up|prod-down|prod-logs|prod-reseed|prod-backup|prod-update"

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

PROD = docker compose -f docker-compose.prod.yml

prod-up:
	$(PROD) up -d --build

prod-down:
	$(PROD) down

prod-logs:
	$(PROD) logs -f

prod-reseed:
	$(PROD) run --rm --build app sh -c 'python seed.py --db "$$EPSILON_DB"'
	$(PROD) restart app

prod-backup:
	mkdir -p backups
	$(PROD) cp app:/data/app.db backups/app-$$(date +%Y%m%d-%H%M).db
	@ls -1t backups | head -1

prod-update:
	if [ -d .git ]; then git pull --ff-only; fi
	$(MAKE) prod-up
