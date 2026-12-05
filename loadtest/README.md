# loadtest: does it scale?

A load test of the Brain (answer-engine, `POST /v1/answer`). It reports requests per second, p95 latency
and where it breaks, and measures the two fixes: an answer cache for frequent questions and async TTS.

The test never loads the shared Apertus gateway. [mock_llm.py](mock_llm.py) stands in for it: it is
OpenAI-compatible, takes 1.5 s per call (±30 %), and answers in the shape each step expects. So the test
measures the pipeline itself: routing, retrieval, checks, memory, JSON, threads. The real model time is
added at the end, from live traces.

```bash
cd loadtest && uv sync
MOCK_LLM_LATENCY_MS=1500 uv run uvicorn mock_llm:app --port 8099 --workers 2          # 1. the fake Apertus
cd ../answer-engine && LLM_BASE_URL=http://127.0.0.1:8099/v1 LLM_API_KEY=mock \
  ANSWER_ENGINE_RETRIEVAL__BACKEND=static ANSWER_ENGINE_SERVER__WORKERS=4 \
  uv run answer-engine serve --port 8040                                                # 2. the Brain
cd ../loadtest && uv run locust -f locustfile.py --headless -u 400 -r 80 -t 60s \
  --host http://127.0.0.1:8040 --csv results/run --only-summary                          # 3. the callers
```

**Traffic model** ([locustfile.py](locustfile.py)):
- Each simulated caller asks a question, then reads or listens for 1–3 s.
- 80 % of the questions are one of the 48 common single-turn ANSWER/GUIDE questions of the Evals.
- 20 % are made unique, so they always miss the cache.
- Set `FREQUENT_SHARE` to change the 80 %.

## Results

Measured on one laptop (16 logical cores, Windows), with Locust, the mock and the Brain on the same machine.
Each run took 60 s. The raw CSV files are in [results/](results/). There were no errors, except in the
800-user run with one worker.

| Run | Users | Requests/s | p50 | p95 | p99 | Errors |
|---|---:|---:|---:|---:|---:|---:|
| no cache, 40 threads (Starlette default) | 50 | 9.7 | 3.1 s | 3.8 s | 4.6 s | 0 |
| no cache, 40 threads | 200 | **11.9** | 13 s | 16 s | 18 s | 0 |
| cache, 40 threads | 50 | 17.3 | 4 ms | 3.4 s | 3.7 s | 0 |
| cache, 40 threads | 200 | 62.8 | 0.6 s | 3.9 s | 4.5 s | 0 |
| cache, 40 threads | 400 | **61.7** | 4.2 s | 6.9 s | 8.8 s | 0 |
| cache, 256 threads | 200 | 75.1 | 6 ms | 3.3 s | 3.7 s | 0 |
| cache, 256 threads | 400 | 138.7 | 9 ms | 3.7 s | 6.2 s | 0 |
| cache, 256 threads, 1 worker | 800 | **157.9** | 2.1 s | 6.8 s | 11 s | 32 (0.3 %) |
| cache, 256 threads, **4 workers** | 800 | **252.1** | 7 ms | 3.9 s | 10 s | 0 |

p95 is the slowest 5 %, which are the cache misses: one understand call and one compose call of 1.5 s each.

## Where it breaks, and the fixes

1. **The thread pool.** The Brain's endpoint is synchronous, so each request in flight holds one thread
   while it waits for Apertus. Starlette allows 40 threads. With about 3 s per answer, that caps one process
   at 40 / 3 ≈ 13 requests/s, and the measurement gave 11.9. Beyond that, requests queue: at 200 users
   without the cache, p50 was 13 s.
   - **Fix:** `server.threads` (default 256, env `ANSWER_ENGINE_SERVER__THREADS`). The work is I/O-bound,
     so threads are cheap.
2. **Frequent questions.** [answer-engine/src/answer_engine/cache.py](../answer-engine/src/answer_engine/cache.py)
   serves a cache hit in a few milliseconds instead of about 3 s, and with no LLM call. At 50 users the
   rate went from 9.7 to 17.3 requests/s: all users, now waiting less, ask more often.
   - **Which questions:** only those whose answer depends on nothing but the words. That means no
     conversation context, guardrails PASS with no suspected injection, and an ANSWER or GUIDE that passed
     every check.
   - **Never cached:** calculations, clarifying questions and handovers.
   - **Key:** the normalised question + locale + channel. TTL 1 h, LRU of 2,000 entries.
3. **One Python process.** At 800 users with one worker, even cache hits took 2 s (p50), and 0.3 % of the
   connections were aborted: the CPU of one process is saturated.
   - **Fix:** `server.workers` (env `ANSWER_ENGINE_SERVER__WORKERS`). With 4 workers: 252 requests/s, 0
     errors, cache hits at 7 ms. At that point Locust itself, on the same laptop, is the limit.
4. **Speech.** [tts-api](../tts-api) gets `POST /v1/speech/jobs`, which returns `202` at once. The bot
   shows the text answer immediately and plays the audio when `GET /v1/speech/jobs/{id}` says `done`.
   - **Audio cache:** keyed by the text and every voice setting, so a frequent answer is synthesized once.
     A repeat is `done` and `cached: true` immediately. The default cap is 64 MB, LRU.

## What this means for about 1 million insured

- **Apertus is the real limit, not the service.** A live turn takes about 12 s: understand on 8B about
  1.3 s, compose on 70B 6–20 s, plus a dialect step for Swiss German
  ([answer-engine/README](../answer-engine/README.md#limits)). So one worker with 256 threads handles about
  256 / 12 ≈ 20 new questions per second, if Apertus keeps up.
- **The cache takes the frequent questions off Apertus.** At an 80 % frequent share, about four questions
  in five never reach the LLM once the cache is warm.
- **Production:**
  - put the answer cache and the audio cache in Redis, under the same keys, so all workers and pods share
    them. Today each worker has its own;
  - run 2–4 workers per pod and scale pods on CPU;
  - size the Apertus deployment for the cache misses only.
- **Not measured here:** Apertus under concurrent load on CSCS. We did not send load to a shared service.

## Limits of this test

- **Same laptop:** the load generator and the service ran on the same machine. Throughput on a server is
  higher.
- **Retrieval:** the `static` backend (5 passages in memory) stands in for knowledge-api, so the hybrid
  search is not in the numbers.
- **Constant mock latency:** one test run was interrupted when the laptop went to sleep. That run was
  discarded and repeated (`tuned-200u`).
