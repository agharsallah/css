# Every process of the voicebot on its default port: the one list of processes, ports and dashboards.
# `make up` (scripts/up.py) and `make dev` (scripts/dev.py) run this file: one prefixed log stream plus
# logs/<name>.log, a process whose health URL already answers is left alone, and one process stopping does not stop
# the others. Any Procfile runner also works (`uvx honcho start`), without those.
# Comment lines above a process belong to it: `#@ health <url>` (ready when it answers) and `#@ open <url> <label>`
# (a page `make up` / `make open` opens in the browser once it answers). Secrets stay in each module's .env.

#@ health http://127.0.0.1:8000/healthz
tts: cd tts-api && exec uv run uvicorn --factory tts_api.main:app_factory --app-dir src --host 127.0.0.1 --port 8000

#@ health http://127.0.0.1:8001/health
speech_in: exec scripts/speech-in.sh

#@ health http://127.0.0.1:8010/health
privacy: cd privacy-filter && exec uv run privacy-filter serve --port 8010

#@ health http://127.0.0.1:8020/health
guardrails: cd guardrails && exec uv run guardrails serve --port 8020

#@ health http://127.0.0.1:8030/health
knowledge: cd knowledge-api && exec uv run knowledge-api serve

#@ health http://127.0.0.1:8040/health
answer: cd answer-engine && exec uv run answer-engine serve

#@ health http://127.0.0.1:8045/health
visual: cd extra_generation && exec uv run extra-generation serve

#@ health http://127.0.0.1:8050/health
sign: cd sign-language/backend && exec uv run sign-api serve

#@ health http://127.0.0.1:8060/health
#@ open http://127.0.0.1:8060/docs orchestrator API docs
orchestrator: cd orchestrator && exec uv run orchestrator serve

#@ health http://127.0.0.1:8090/health
mcp: cd mcp-server && exec uv run css-mcp http --port 8090

#@ health http://localhost:5180/
#@ open http://localhost:5180/ voicebot app
#@ open http://localhost:5180/trace.html trace / audit view
web: cd web && exec pnpm dev

#@ health http://127.0.0.1:8070/api/meta
devdash: cd devdash/server && exec uv run devdash serve

#@ health http://localhost:5190/
#@ open http://localhost:5190/ devdash
devdash_web: cd devdash/web && exec pnpm dev

#@ health http://127.0.0.1:8765/dashboard/
#@ open http://127.0.0.1:8765/dashboard/ guardrails-eval dashboard
guard_eval: cd guardrails-eval && exec uv run guard-eval dashboard --no-browser

#@ health http://localhost:5173/
#@ open http://localhost:5173/ sign-language app
sign_web: cd sign-language/frontend && exec pnpm dev --port 5173 --strictPort

#@ health http://127.0.0.1:8095/healthz
#@ open https://corpus.ionloft.com/ corpus scraping dashboard
#@ open http://127.0.0.1:8095/dashboard qdrant dashboard (key filled)
qdrant_ui: exec python3 scripts/qdrant_ui.py

#@ health http://localhost:5185/
#@ open http://localhost:5185/ visual playground (charts and slides)
visual_web: cd extra_generation/web && exec pnpm dev
