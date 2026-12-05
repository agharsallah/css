# mcp-server (css-mcp)

The voicebot as an **MCP server** (Model Context Protocol, version **2026-07-28**, Python SDK `mcp>=2.3`, `MCPServer`).
Any MCP client (Claude Desktop, Claude Code, claude.ai connectors, other agents) gets one tool, `ask_css`. One call
runs the **whole workflow** through the orchestrator and returns its grounded answer:

```
MCP client ─▶ css-mcp (stdio or :8090/mcp) ─▶ orchestrator :8060 /v1/turn
                                               ├─ privacy-filter  (mask personal data)
                                               ├─ guardrails      (PASS or a reviewed safe response)
                                               └─ answer-engine   (knowledge-api: BAG + css.ch, sources, session memory)
```

Like the browser, it talks **only** to the orchestrator: the failure matrix, circuit breakers, deadline, traces and
the reviewed messages of `config/responses.yaml` all apply unchanged. No locale, term or response is defined here.

## Tools

| Tool | What |
|---|---|
| `ask_css(question, locale?, session_id?)` | one turn. Structured result: `answer` (markdown, `[n]` markers), `answer_markdown` (ready to show: each `[n]` linked, source list below), `sources`, `grounded`, `citation_issues`, `follow_up_question`, `next_step`, `uncertainty`, `guard_verdict`, `emergency_number`, `fallback`, `failures`, `personal_data_masked`, `language`, `locale`, `session_id`, `trace_id`, `timings_ms`. Progress notifications: privacy → guard → answer |
| `list_locales()` | the locales `ask_css` accepts (from `/v1/config`, sign languages left out) and which parts are up |
| `get_trace(trace_id)` | the audit trail of a turn (`/v1/traces/{id}`) |
| `check_health()` | `/health`: each service, latency, circuit breaker |
| `forget_conversation(session_id)` | `DELETE /v1/sessions/{id}` |

Also the resource `css://locales` and the prompt `insurance_question`. The server's `instructions` tell the client
model to relay the answer faithfully and to give a non-`PASS` verdict's reviewed response as it is.

## Citations

answer-engine writes the answer only from the passages knowledge-api found in the collected BAG / css.ch pages and
removes any `[n]` that points at no passage (`answer_engine/checks.py`). This server keeps that true and makes it
usable for a client (`citations.py`):

- sources are renumbered `1..k` in reading order (answer-engine's numbers have gaps: `[2]`, `[4]`);
- each source: `title`, `url` (the collected page, in the answer's language when the corpus has the translation),
  `link`, `publisher`, `section` (heading path of the cited passage), `content_id` (corpus id), `kind`
  (`corpus`, or `fact_sheet` when answer-engine fell back to `Evals/facts.md` because knowledge-api was unavailable);
- `link` = `url` + a text fragment (`#:~:text=<heading>`) that scrolls to the cited heading, only when `url` is the
  page the passage was taken from (answer-engine's `passage_url`; a translated page has other headings);
- `grounded: true` only for a PASS answer whose every `[n]` resolves; `citation_issues` lists anything removed.

**Live check: `uv run css-mcp verify`** asks the cases in `eval/citation_cases.json` through this server (as a
client would) and checks each answer against the corpus: verdict, grounded, `[n]` = `1..k`; per source the corpus
has its `content_id`, the URL is that page or one of its translations, the section is one of its headings, every
figure of the answer (> 12) is in the cited section or its page, the case's figures from `Evals/facts.md` are in the
answer; the link opens and the deep-linked heading is on the live page. Warnings (heuristics): a source that
supports nothing in the answer, all markers in the last sentence, a "Source:" line. Report:
`eval_runs/citations-*.json`. Costs one turn per case (Apertus); needs the stack and knowledge-api
(`KNOWLEDGE_API_URL` / `KEY`, else `../answer-engine/.env`). `--case <id>`, `--no-http`, `--orchestrator <url>`.

## Audit trail

Every `ask_css` call is one orchestrator turn with its full trace (`orchestrator/traces/*.jsonl`: spans of
privacy-filter, guardrails, answer-engine with its retrieval and checks, masked text only), and two things mark it
as an MCP turn:

- its session id starts with `mcp-` (generated here for a new conversation): devdash files it under source **`mcp`**
  (Traces, Sessions, Errors and Stats filters; on the service map an "MCP clients" entrance with its own edge, and the
  mcp-server lamp from `GET /health`);
- the trace input has `client: mcp:<client name>/<version>` (from the request's MCP `clientInfo`, e.g.
  `mcp:claude-code/2.1.0`), shown as *Client* in devdash's trace detail.

Each tool call (also `get_trace`, `check_health`, `forget_conversation`, and failures) writes one audit line to
stderr, so to `logs/mcp.log` under `make up` (devdash's Logs view, service `mcp`):

```
INFO css_mcp.audit tool=ask_css client=mcp:claude-code/2.1.0 outcome=ok ms=14210 session=mcp-3f… trace=… verdict=PASS sources=2 grounded=True fallback=False locale=de-CH
```

Ids and outcomes only: the question never reaches a log (the masked text is in the trace).

**Conversations.** 2026-07-28 has no protocol sessions (no `Mcp-Session-Id`, no `initialize`): the conversation is the
`session_id` the client model passes back from the previous answer.

**Privacy.** The orchestrator masks personal data before any other service, but the MCP client (and its LLM provider)
sees the user's raw question: that is the client's side of the deal, not ours.

## Run it

`make up` / `make dev` start it with everything else (Procfile process `mcp`: `css-mcp http --port 8090`, ready
when `GET /health` answers; `python3 scripts/dev.py mcp` alone). By hand, the orchestrator and its services must be up.

```sh
cd mcp-server
uv sync
uv run pytest -q && uv run ruff check src tests     # offline: a real MCP client against a fake orchestrator
uv run css-mcp                                      # stdio (what Claude Desktop / Claude Code launch)
uv run css-mcp http --port 8090                     # Streamable HTTP at http://127.0.0.1:8090/mcp
uv run mcp dev src/css_mcp/server.py:build_server   # MCP Inspector (optional)
```

| Env | Default | |
|---|---|---|
| `ORCHESTRATOR_URL` | `http://127.0.0.1:8060` | where the orchestrator runs |
| `CSS_MCP_TIMEOUT_S` | `75` | per call (the orchestrator's own turn deadline is 60 s) |

## Hook it to a client

**Claude Code, in this repo**: already registered. The root `.mcp.json` (project scope, checked in) has
`css-voicebot` → `http://127.0.0.1:8090/mcp`, so with `make up` running, Claude Code in this repo offers it (it asks
once to approve project servers; `/mcp` shows its status). Elsewhere, or without `make up`, a stdio entry starts it
on demand:

```sh
claude mcp add css-voicebot -- uv --directory "/ABSOLUTE/PATH/TO/css/mcp-server" run css-mcp
```

**Claude Desktop**: `~/Library/Application Support/Claude/claude_desktop_config.json` (use the full path of `uv`,
`which uv`, and the absolute path of this folder), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "css-voicebot": {
      "command": "/ABSOLUTE/PATH/TO/uv",
      "args": ["--directory", "/ABSOLUTE/PATH/TO/css/mcp-server", "run", "css-mcp"],
      "env": { "ORCHESTRATOR_URL": "http://127.0.0.1:8060" }
    }
  }
}
```

**Any other client / agent**: a stdio command (`uv --directory … run css-mcp`) or the HTTP endpoint `…/mcp`. From
Python:

```python
from mcp import Client

async with Client("http://127.0.0.1:8090/mcp") as client:
    r = await client.call_tool("ask_css", {"question": "Was ist die Franchise?", "locale": "gsw-BE"})
    print(r.structured_content["answer"])
```

The HTTP endpoint has no auth and binds to 127.0.0.1 (DNS-rebinding protection on). To expose it beyond the laptop,
put it behind auth first (`MCPServer(auth=…, token_verifier=…)`).
