MANAGE=uv run python manage.py

help: ## Shows this help
	@echo "$$(grep -h '#\{2\}' $(MAKEFILE_LIST) | sed 's/: #\{2\} /	/' | column -t -s '	')"

install: ## Install the project for local dev
	uv sync --upgrade
	bun install

clean: ## Remove temporary files
	rm -rf MANIFEST
	rm -rf build
	rm -rf dist
	rm -rf *.egg-info
	find . -name "*.pyc" -delete
	find . -name ".DS_Store" -delete

# Note: make sure to install the hstore extension in template1
test: ## Run test suite
	$(MANAGE) test --noinput

tdd: ## Run tests with a watcher
	nodemon --ext py -x sh -c "$(MANAGE) test --failfast --keepdb || true"

dev: ## Run the development server
	bun run dev

lint: ## Check project linting rules
lint: lint-py lint-js

lint-py: ## Check Python linting rules
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy .

lint-js: ## Check JS and CSS linting rules
	bun lint
	bun run format:check

delint: ## Fix fixable linting errors
	uv run ruff format .
	uv run ruff check . --fix
	bun lint --fix
	bun run format

resetmigrations:
	find . -name "0001_initial.py" -delete
	$(MANAGE) makemigrations receipts lazy_geo
	uv run ruff format .

resetdb: ## Delete and recreate the database
	-phd dropdb
	phd createdb
	phd psql -c 'CREATE EXTENSION postgis;'
	$(MANAGE) migrate --noinput

admin: ## Set up a local admin/admin account
	echo "from django.contrib.auth import get_user_model; \
	  User = get_user_model(); \
	  User.objects.create_superuser('admin', 'admin@example.com', 'admin')" | \
	  $(MANAGE) shell

.PHONY: data
# As of 2026-11-02 the data is 755.64MB and takes 8m43s to download
# Sorting takes 28s
data:
	wget --continue --progress=bar:force \
	  'https://data.texas.gov/api/views/naix-2893/rows.csv?accessType=DOWNLOAD&api_foundry=true' \
	  -O data/Mixed_Beverage_Gross_Receipts.csv
	(head -n 1 data/Mixed_Beverage_Gross_Receipts.csv && \
	 tail -n +2 data/Mixed_Beverage_Gross_Receipts.csv | \
	 sort --buffer-size=2G --parallel=4) > data/Mixed_Beverage_Gross_Receipts_sorted.csv
	rm data/Mixed_Beverage_Gross_Receipts.csv

# Takes 5m9s to run from scratch
slurp: ## Import downloaded CSVs
	$(MANAGE) slurp data/Mixed_Beverage_Gross_Receipts_sorted.csv

# Takes ~3m7s to run from scratch
process: ## Generate stats
	$(MANAGE) post_process

slurp_api: ## Import new data from the API
	$(MANAGE) slurp_api

update: ## Shortcut for 'make slurp_api process'
update: slurp_api process

import: ## Shortcut for 'make data slurp process'
import: data slurp process

# To mass import these, run:
# $ find ~/Downloads -name "geo_export_geo*" -exec ./manage.py geo_import --ignore-pk {} \;
.PHONY: geo_export.csv
geo_export.csv:
	$(MANAGE) geo_export

# use these tasks to transfer geocoding data from one database to another
# say... between `resetdb` calls
dump_geo:
	$(MANAGE) dump_geo > data/geo_data.jsonl
load_geo:
	$(MANAGE) load_geo data/geo_data.jsonl

site: ## Create a static site version of the app
	bun run build
	mkdir -p _site
	cd _site && wget -r localhost:8000 --force-html -e robots=off -nH -nv --max-redirect 0 || true
	$(MANAGE) site --overwrite

site-preview: ## Preview static site
	cd _site && python -m http.server
