# One command per job for the whole repo. Each module keeps its own commands (see CLAUDE.md); these call them.
#
#   make up           the whole system: doctor, every process, a status table, the dashboards in the browser
#   make down         stop what `make up` / `make dev` started (and nothing else)
#   make open         open the dashboards again (those that answer)
#   make doctor       is this laptop ready? keys (names only), hosted knowledge-api, Apertus, ports, uv/pnpm
#   make dev          every process without doctor, table or browser: one prefixed log (Procfile, scripts/dev.py)
#   make check        every module's tests and lints, offline (scripts/check.py); fails if any fails
#   make health       the orchestrator's /health as a table
#   make eval-smoke   the check before a demo and after a prompt/model/config change: dev, 2 cases per type, no audio
#   make eval         the full quality gate: every layer, both splits (holdout scored once per step)
#
# The evals need the services (`make dev`) and spend Apertus calls (the budget is printed first; --max-calls refuses
# a run above it). `make eval` also spends ElevenLabs credits: at most 10 Speech-in clips and 3 speech-out round trips.

PYTHON ?= python3
ORCH    = cd orchestrator && uv run orchestrator

# Exit codes of `orchestrator eval`: 1 a gate failed (--strict), 2 refused by --max-calls, 3 worse than --compare.
EVAL_SMOKE_ARGS = --split dev --sample-per-type 2 --robustness 2 --judge-sample 6 --strict --max-calls 400 \
                  --name smoke
EVAL_FULL_ARGS  = --full --strict --max-calls 6000 --max-failures 20 --audio-limit 10 --speech-out-limit 3 \
                  --name full

.PHONY: help up down open doctor dev check health eval-smoke eval

help:
	@sed -n 's/^#   //p' Makefile

# ONLY="a b" / SKIP="a b": fewer processes (names from the Procfile); NO_OPEN=1: no browser; ARGS: any other option
up:
	@$(PYTHON) scripts/up.py $(ONLY) $(if $(SKIP),--skip $(SKIP)) $(if $(NO_OPEN),--no-open) $(ARGS)

down:
	@$(PYTHON) scripts/up.py down

open:
	@$(PYTHON) scripts/up.py open

doctor:
	@$(PYTHON) scripts/doctor.py $(ARGS)

dev:
	@$(PYTHON) scripts/dev.py $(ONLY) $(if $(SKIP),--skip $(SKIP))

check:
	@$(PYTHON) scripts/check.py $(ONLY)

health:
	@$(PYTHON) scripts/health.py

eval-smoke:
	$(ORCH) eval $(EVAL_SMOKE_ARGS) $(ARGS)

eval:
	$(ORCH) eval $(EVAL_FULL_ARGS) $(ARGS)
