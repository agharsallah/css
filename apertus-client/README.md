# apertus-client

One shared way to call **Apertus v1.5** (Keera / CSCS gateway) from every module of the voicebot, so nobody writes
their own HTTP code, retries or JSON parsing.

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

In your module's folder (it must use `uv`):

```sh
uv add --editable ../apertus-client
```

This adds to your `pyproject.toml`:

```toml
dependencies = ["apertus-client"]

[tool.uv.sources]
apertus-client = { path = "../apertus-client", editable = true }
```

`editable` means a fix in `apertus-client/` reaches every module at once, without reinstalling.

## 3. Use it

```python
from apertus_client import ApertusClient, ApertusError, MODEL_70B

client = ApertusClient()                    # model from LLM_NAME (default apertus-v1-5-8b)

# one question
text = client.ask("Erkläre die Franchise in einem Satz.", system="Antworte auf Deutsch, kurz.")

# a whole conversation
text = client.chat([
    {"role": "system", "content": "You are ..."},
    {"role": "user", "content": "..."},
])

# an answer you need as data: say "answer in JSON" in your prompt
data = client.chat_json(messages)           # -> dict or list

# another model, for this client or for one call
big = ApertusClient(model=MODEL_70B)
text = client.ask("...", model=MODEL_70B, temperature=0.7, max_tokens=1500)

try:
    client.ask("...")
except ApertusError:
    ...                                     # gateway down, wrong key, not configured: decide what your module does
```

| Option | Default | Note |
|---|---|---|
| `temperature` | `0` | same answer every time: right for extraction and classification. Raise it for more varied wording. |
| `max_tokens` | `800` | length limit of the answer |
| `model` | `LLM_NAME` | `MODEL_8B`, `MODEL_70B`, `MODEL_8B_THINKING`, `MODEL_70B_THINKING` |
| anything else | | passed to the gateway as is, e.g. `tools=[...]` |

## Models (Keera gateway)

| Constant | Model | Use for |
|---|---|---|
| `MODEL_8B` | `apertus-v1-5-8b` | fast steps on every turn (routing, extraction). About 0.2 s per short request. |
| `MODEL_70B` | `apertus-v1-5-70b` | better German/French answers. About 7x slower. |
| `MODEL_8B_THINKING`, `MODEL_70B_THINKING` | `…-thinking` | reasons before answering; slower, no tool calls |

## What it does for you

- **Retries**: on a timeout, a 429 (rate limit) or a 5xx it waits 1 s, then 2 s, and tries again (2 retries).
  A 401 or 400 fails at once, since retrying will not help.
- **One error type**: everything that goes wrong is an `ApertusError`.
- **Privacy**: it never logs messages or answers, since they can contain customer text.

## Tests

```sh
uv run pytest -q        # offline: the gateway is faked, no key needed
```
