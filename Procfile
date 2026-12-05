# Every process of the voicebot on its default port. `make dev` runs this file with scripts/dev.py: one prefixed
# log stream, a process whose health URL already answers is left alone, and one process stopping does not stop the
# others. Any Procfile runner also works (`uvx honcho start`), without those three.
# A `#@ health <url>` line belongs to the process below it. Secrets stay in each module's .env.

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

#@ health http://127.0.0.1:8050/health
sign: cd sign-language/backend && exec uv run sign-api serve

#@ health http://127.0.0.1:8060/health
orchestrator: cd orchestrator && exec uv run orchestrator serve

#@ health http://localhost:5180/
web: cd web && exec pnpm dev
