# Developer loop. The server is deployed from vps-contabo (Ansible role bag_corpus).
TEST_DB := postgresql://bag_corpus:bag_corpus@127.0.0.1:25432/bag_corpus_test

.PHONY: dev help dev-up dev-down migrate sample run serve test test-integration lint tunnel server-doctor server-migrate server-status server-sample server-index server-serve

help: ## Show targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-17s %s\n", $$1, $$2}'

dev-up: ## Start local Postgres 18 (:25432) and Qdrant (:26333) with podman
	podman start bagcorpus-dev-pg 2>/dev/null || podman run -d --name bagcorpus-dev-pg -e POSTGRES_USER=bag_corpus \
	  -e POSTGRES_PASSWORD=bag_corpus -e POSTGRES_DB=bag_corpus -p 127.0.0.1:25432:5432 \
	  -v bagcorpus-dev-pg:/var/lib/postgresql docker.io/pgvector/pgvector:pg18
	podman start bagcorpus-dev-qdrant 2>/dev/null || podman run -d --name bagcorpus-dev-qdrant \
	  -e QDRANT__SERVICE__API_KEY=dev-key -e QDRANT__TELEMETRY_DISABLED=true -p 127.0.0.1:26333:6333 \
	  -v bagcorpus-dev-qdrant:/qdrant/storage docker.io/qdrant/qdrant:v1.20.3

dev-down: ## Stop the local containers (data kept in volumes)
	podman stop bagcorpus-dev-pg bagcorpus-dev-qdrant

migrate: ## Create or upgrade the schema
	uv run bagcorpus migrate

sample: ## A small polite run: 5 pages and 5 press releases per language
	uv run bagcorpus run --limit 5

run: ## The full pipeline (about 2 h for a complete page sweep at 1 request/s)
	uv run bagcorpus run

serve: ## Dashboard on http://127.0.0.1:4300
	uv run bagcorpus serve

test: ## Unit and use-case tests (no network, no database)
	uv run pytest -q

test-integration: ## Repository tests against the local Postgres
	-podman exec bagcorpus-dev-pg createdb -U bag_corpus bag_corpus_test 2>/dev/null
	BAGCORPUS_TEST_DATABASE_URL=$(TEST_DB) uv run pytest -q -m integration

lint: ## ruff
	uv run ruff check src tests

# .env points at the server (through `make tunnel`); .env.dev at the local containers: `make dev ARGS="status"`
dev: ## Run a bagcorpus command against the local containers: make dev ARGS="run --limit 5"
	set -a && . ./.env.dev && set +a && uv run bagcorpus $(ARGS)

# ---------- the server's Postgres and Qdrant, through SSH (secrets in .env.server, from vps-contabo/.env) ----------
VPS := -p 3333 root@38.242.217.131
SERVER := set -a && . ./.env.server && set +a &&

tunnel: ## Forward the server's Postgres (:15432), Qdrant (:16333) and dashboard (:14300) to 127.0.0.1; leave it open
	ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 \
	  -L 127.0.0.1:15432:127.0.0.1:5432 -L 127.0.0.1:16333:127.0.0.1:6333 \
	  -L 127.0.0.1:14300:127.0.0.1:4300 $(VPS)

server-doctor: ## Check the server's Postgres and Qdrant (and the site) through the tunnel
	$(SERVER) uv run bagcorpus doctor

server-migrate: ## Create or upgrade the schema on the server's database
	$(SERVER) uv run bagcorpus migrate

server-status: ## Counts and freshness of the server's corpus
	$(SERVER) uv run bagcorpus status

server-sample: ## A small polite run into the server's stores
	$(SERVER) uv run bagcorpus run --limit 5

server-index: ## Chunk and embed into the server's Qdrant
	$(SERVER) uv run bagcorpus index

server-serve: ## The dashboard over the server's database, on http://127.0.0.1:4301
	$(SERVER) uv run bagcorpus serve --port 4301
