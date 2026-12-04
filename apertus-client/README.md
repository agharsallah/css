# apertus-client

One shared way to call **Apertus v1.5** (Keera / CSCS gateway) from every module of the voicebot: system prompts,
follow-up conversations, tool calling, JSON answers and streaming, with retries and errors handled for you.

## 1. Set your key once

Copy [.env.example](.env.example) to `apertus-client/.env` (or to the repository root) and put your key in it.
It is git-ignored, never commit it.

```sh
LLM_NAME=apertus-v1-5-8b
LLM_BASE_URL=https://gateway.keera.ch/api/v1
LLM_API_KEY=keera_sk_...
```

Every module finds it. The client looks for `.env` in the current folder and every folder above it up to the
repository root, then in `apertus-client/.env`. A `.env` in your own module folder wins (e.g. to use another
model), and a real environment variable wins over every file.

## 2. Add it to your module

```sh
uv add --editable ../apertus-client      # in your module's folder
```

`editable`: a fix in `apertus-client/` reaches every module at once, without reinstalling.

## 3. Use it

### One question

```python
from apertus_client import ApertusClient

client = ApertusClient(system="Du erklärst die Schweizer Krankenversicherung einfach und kurz.")
client.ask("Was ist der Unterschied zwischen Franchise und Selbstbehalt?")      # -> str
```

### System prompt

Three places, the most specific wins: **the call > the messages > the client**.

```python
from apertus_client import ApertusClient, system, user

client = ApertusClient(system="Default for every call")
client.ask("...", system="Only for this call")
client.chat([system("In the messages"), user("...")])
```

### Follow-up questions (conversation with history)

```python
chat = client.conversation(system="Antworte auf Deutsch, Schritt für Schritt.")
chat.ask("Ich habe eine Rechnung über 1000 Franken, meine Franchise ist 300.")
chat.ask("Und wenn die Franchise 500 wäre?")       # still knows the 1000 Franken
chat.messages          # the whole history (system prompt first), plain dicts: log it or save it as JSON
chat.usage             # tokens used so far
chat.reset()           # start over, same system prompt
```

- If a request fails, the question is taken back out of the history: just ask again.
- Only the last `max_turns=20` turns are kept, so long chats do not overflow the model's context.
- If the gateway still says the conversation is too long for the model (`context_length_exceeded`), the oldest
  turns are dropped one at a time and the request is sent again. The system prompt and the current question stay.
- Every request of a conversation carries the same `chat.session_id` (`X-Keera-Session` header), so the gateway's
  logs show them together. Pass your own, e.g. the call id: `client.conversation(session_id="call-42")`.
- `chat.add({...})` puts in messages by hand, e.g. context from another module, or a history restored from storage.
- Options for every turn: `client.conversation(temperature=0.5, model=MODEL_70B)`, or per turn: `chat.ask("...", max_tokens=300)`.

### Tool calling (the model uses your Python functions)

```python
from typing import Annotated, Literal
from apertus_client import tool, user

@tool
def split_bill(bill: Annotated[float, "Bill amount in CHF"],
               franchise: Annotated[float, "Yearly deductible in CHF"],
               already_paid: Annotated[float, "Costs already counted this year"] = 0) -> dict:
    """Compute how a medical bill is split between the insured person and the insurer."""
    ...
    return {"you_pay": 370, "insurer_pays": 630}

run = client.run_tools([user("Rechnung 1000 Franken, Franchise 300. Was zahle ich?")],
                       tools=[split_bill], tool_choice="required")
run.content       # "Sie zahlen 370 Franken."
run.tool_calls    # [ToolCall(name="split_bill", arguments={"bill": 1000, "franchise": 300})]
run.messages      # the tool calls, results and final answer, to append to your own history
```

- The schema the model sees is built from the function: the **docstring** is the description (the model reads
  it to decide when to call), `Annotated[type, "text"]` describes a parameter, and a parameter without a default is
  required. Types: `str int float bool list[...] dict Literal[...] X | None`. Check what the model sees with
  `print(describe([split_bill]))`.
- **`tool_choice="required"` when the tool must be used.** With the default `"auto"` the model decides, and in
  our tests 70B sometimes did the maths itself instead of calling the calculator. To force one specific tool:
  `tool_choice={"type": "function", "function": {"name": "split_bill"}}`. Forcing applies to the first round only.
- If a tool raises, gets wrong arguments or does not exist, the model gets `{"error": "..."}` back and can
  correct itself or tell the user: the conversation never crashes on a tool.
- At most `max_steps=5` rounds, then `ToolLoopError`.
- In a conversation: `client.conversation(tools=[split_bill])`, every turn can use them.
- `client.complete(..., tools=[...])` only *returns* the calls (`response.tool_calls`) without running them,
  if you want to run them yourself.
- The `-thinking` models do not support tools.

### JSON answers

```python
data = client.chat_json([system('Answer in JSON: {"mode": "ANSWER|CLARIFY|GUIDE|HANDOVER"}'), user(text)])
```

Switches on the gateway's JSON mode and parses the answer (code fences and stray text are tolerated).
Raises `ResponseError` if the model did not answer with valid JSON. Say in the prompt which keys you expect.

### Streaming (text arrives as it is generated)

```python
for piece in client.stream([user("...")]):
    print(piece, end="", flush=True)        # first words after ~0.1 s: start the UI or text-to-speech early

for piece in chat.stream("..."):            # in a conversation: the answer enters the history at the end
    ...
```

### The full answer

`client.complete(messages)` returns a `ChatResponse`:

| Field | |
|---|---|
| `content` | the text |
| `tool_calls` | the tools the model wants to call |
| `reasoning` | the thinking of the `-thinking` models (`None` for the others) |
| `finish_reason` | `"stop"`, `"length"` (cut off by `max_tokens`: `response.truncated` is `True`), `"tool_calls"` |
| `usage` | `prompt_tokens`, `completion_tokens`, `total_tokens` |
| `meta` | what the gateway reports in its headers (below) |

### Gateway information: request id, rate limit, budget

Every answer carries the Keera gateway's response headers in `response.meta`, and the client keeps the latest in
`client.last_meta` (also after `ask()`, `stream()` and `list_models()`):

| Field | Header | |
|---|---|---|
| `request_id` | `X-Request-Id` | quote it to the gateway's admins to find a request |
| `model` | `X-Keera-Model` | the model that really answered |
| `requests_limit`, `requests_remaining` | `X-RateLimit-Limit-Requests`, `X-RateLimit-Remaining-Requests` | per minute |
| `budget_limit_chf`, `budget_remaining_chf`, `budget_reset`, `budget_scope` | `X-Keera-Budget-*` | when a budget is set |

A field is `None` when the gateway did not send the header. Each request also sends `X-Keera-Client:
apertus-client/<version>`.

```python
client.list_models()     # [ModelInfo(id="apertus-v1-5-8b", max_context_tokens=262144, capabilities=("vision",)...)]
```

### Options

On the client (default for every call) or on any call:

| Option | Default | |
|---|---|---|
| `model` | `LLM_NAME` | `MODEL_8B`, `MODEL_70B`, `MODEL_8B_THINKING`, `MODEL_70B_THINKING` |
| `temperature` | `0` | the same answer every time (extraction, routing). 0.3-0.7 for more natural wording |
| `max_tokens` | `800` | length limit of the answer |
| `json_mode` | `False` | ask for a JSON answer (`chat_json` sets it) |
| anything else | | passed to the gateway as is, e.g. `seed=1`, `stop=[...]`, `top_p=0.9` |

Environment: `LLM_TIMEOUT` (seconds per request, default 60), `LLM_MAX_RETRIES` (default 2).

### Errors

Everything is an `ApertusError`; catch the subclasses to react differently:

| Error | When | What to do |
|---|---|---|
| `ConfigError` | no key in `.env` | fix the configuration |
| `GatewayError` | 400, 401, 403, 404...: the request is wrong | fix the request; not retried |
| `ContextLengthError` | the messages are too long for the model (a `GatewayError`) | shorten them (a conversation does it itself) |
| `UnavailableError` | timeouts, 429, 5xx, still failing after the retries | fall back, or tell the user to try later |
| `QuotaError` | budget, credit, daily or monthly quota used up (an `UnavailableError`) | not retried: it resets later |
| `ResponseError` | no valid JSON when JSON was asked | retry with a clearer prompt, or fall back |
| `ToolLoopError` | still calling tools after `max_steps` | check the tools and the prompt |

`GatewayError` and `QuotaError` carry `.status`, `.code` (the [Keera error code](https://docs.keera.ch/reference/errors),
e.g. `expired_api_key`, `model_not_found`, `filter_refused`) and `.request_id`. For the common codes the message
also says what to do, e.g. `wrong_base_url` -> "LLM_BASE_URL must end in /api/v1".

```python
try:
    answer = client.ask(question)
except UnavailableError:
    answer = "Ich bin gerade nicht erreichbar. Bitte wenden Sie sich an eine Beraterin oder einen Berater."
```

## Models (Keera gateway, measured December 2026)

| Constant | Model | Use for |
|---|---|---|
| `MODEL_8B` | `apertus-v1-5-8b` | fast steps on every turn (routing, extraction): ~0.2 s for a short request |
| `MODEL_70B` | `apertus-v1-5-70b` | better German and French answers, about 7x slower |
| `MODEL_8B_THINKING`, `MODEL_70B_THINKING` | `…-thinking` | reasons first (`response.reasoning`), slower, no tools |

All four have a 262,144-token context and run in Switzerland (`location: "ch"`). `client.list_models()` shows
what your key may use.

**Don't trust the model's own knowledge for facts.** In our tests 8B said the smallest adult franchise is
CHF 100 (it is 300). Amounts and rules must come from retrieved sources or from code (a tool).

## Good practice built in

- **Retries** with exponential backoff and jitter on timeouts, 429 and 5xx, honouring `Retry-After`.
  Errors that retrying cannot fix fail at once, including a used-up budget or daily/monthly quota.
- **Privacy**: messages and answers are never logged (only model, status and timing at DEBUG level), and the key is
  hidden from `print(settings)`.
- **One HTTP connection pool per client**: create one client and reuse it; `with ApertusClient() as client:`
  closes it at the end.
- **Plain-dict messages** (OpenAI format): easy to log, store, test, or send to another service.

## Code map

| File | What it does |
|---|---|
| [client.py](src/apertus_client/client.py) | `ApertusClient`: ask, chat, complete, chat_json, stream, run_tools, conversation |
| [conversation.py](src/apertus_client/conversation.py) | `Conversation`: history, follow-ups, trimming |
| [tools.py](src/apertus_client/tools.py) | `@tool`, `Tool`, `Toolbox`: schema from type hints, safe execution |
| [messages.py](src/apertus_client/messages.py) | `system()`, `user()`, ...; `ChatResponse`, `ToolCall`, `Usage`, `GatewayMeta`, `ModelInfo` |
| [transport.py](src/apertus_client/transport.py) | HTTP, retries, streaming, Keera error codes: the only file that talks to the network |
| [settings.py](src/apertus_client/settings.py) | `.env` and environment variables, model names |
| [errors.py](src/apertus_client/errors.py) | the error types |
| [parsing.py](src/apertus_client/parsing.py) | `extract_json` |

## Gateway documentation

[docs.keera.ch](https://docs.keera.ch) ([llms.txt](https://docs.keera.ch/llms.txt)): [API endpoints and headers](https://docs.keera.ch/use/api),
[error codes](https://docs.keera.ch/reference/errors), [models](https://docs.keera.ch/manage/models),
[keys](https://docs.keera.ch/manage/projects-and-keys).

## Tests

```sh
uv run pytest -q          # 69 offline tests: the gateway is faked, no key needed
uv run pytest -m live     # 9 tests against the real gateway (uses the shared quota)
```
