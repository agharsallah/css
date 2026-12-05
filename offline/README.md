# Offline mode: the air-gapped variant

The same voicebot, with nothing leaving the machine. No gateway, no Hugging Face Job, no cloud voice. Every
model is open-weight and runs on one laptop with an 8 GB GPU. The code is the same as in the hosted variant; only
the endpoints change, through environment variables. This shows the sovereignty argument concretely: CSS could
run the whole stack in its own data centre, or on a single machine that has no network at all.

## Two variants, one codebase

| | **CSCS variant** (default) | **Air-gapped variant** (this folder) |
|---|---|---|
| LLM | Apertus v1.5 8B (understand) + 70B (compose, dialect, repair) on the CSCS / Keera gateway | Apertus 8B, 4-bit GGUF (Q4_K_M, about 5 GB), llama.cpp `llama-server` on the local GPU, every step |
| Speech-in | whisper-large-v3 (language ID) + Scribe (today's default, ElevenLabs API) or Nemotron Swiss German (HF Job, 80 GB GPU) | whisper-large-v3 (faster-whisper int8) on the CPU |
| Speech-out | ElevenLabs `eleven_v4`, or Piper | Piper SwissDial voices (CPU), pre-downloaded |
| Knowledge | Postgres + Qdrant on the VPS | The same corpus restored into local Postgres + Qdrant ([compose.yaml](../scrapping-pipeline/compose.yaml)); the curated [supplements](../knowledge-api/corpus/supplements/README.md) are files anyway |
| Bill photos | docTR OCR, local | docTR OCR, local (unchanged) |
| Data leaving the machine | LLM prompts to CSCS (Swiss, after the privacy filter); audio to Scribe (US) or the Nemotron job | **none** |
| Where it fits | Production: answer quality, the 70B model, concurrent users | Sovereignty demo, a branch office with sensitive data, a fallback when the gateway is down |

## GPU budget (8 GB, RTX 5060 Laptop)

| Component | Where | Memory |
|---|---|---|
| Apertus 8B Q4_K_M | GPU | about 5.0 GB weights + 0.5 GB KV cache at `-c 4096` |
| whisper-large-v3, int8 | CPU (`STT_DEVICE=cpu`) | about 2 GB RAM |
| multilingual-e5-large q8 (knowledge-api) | CPU, ONNX | about 0.6 GB RAM |
| Piper voices | CPU | about 60 MB per dialect |
| docTR OCR | CPU | about 0.3 GB RAM |

Both whisper and Apertus in fp16 on 8 GB do not fit. Apertus goes on the GPU because generation is the slow
step. whisper on the CPU costs a few seconds per question. With a 12 GB GPU, set `STT_DEVICE=cuda`
`STT_COMPUTE_TYPE=int8_float16`.

## Set up (once, while still online)

```bash
cp offline/offline.env.example offline/.env           # then load it in each shell, e.g. `set -a; . offline/.env; set +a`

# 1. Apertus 8B, 4-bit. Prefer converting the official weights yourself (no third-party file in the chain):
git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp && cmake -B build -DGGML_CUDA=ON && cmake --build build -j
huggingface-cli download swiss-ai/Apertus-8B-Instruct-2509 --local-dir models/apertus-8b
python convert_hf_to_gguf.py models/apertus-8b --outtype bf16 --outfile apertus-8b-bf16.gguf
./build/bin/llama-quantize apertus-8b-bf16.gguf apertus-8b-Q4_K_M.gguf Q4_K_M
#    Quick start instead: a community build, e.g. hf.co/jondale/Apertus-8B-Instruct-2509-GGUF (Q4_K_M).

# 2. Speech-in, Piper voices and the embedder into the local caches
python -c "from faster_whisper import WhisperModel; WhisperModel('Systran/faster-whisper-large-v3', device='cpu', compute_type='int8')"
#    Piper: see tts-api/docs/CONFIGURATION.md#pre-downloading-piper-voices (into TTS_PIPER_VOICE_DIR)
#    knowledge-api: start it once online; it caches Xenova/multilingual-e5-large

# 3. The corpus: a dump of the server's Postgres and a Qdrant snapshot, restored locally
cd scrapping-pipeline && podman compose up -d          # Postgres :25432, Qdrant :26333 (or docker compose)
pg_restore -d postgresql://bag_corpus:bag_corpus@127.0.0.1:25432/bag_corpus corpus.dump
curl -X POST -H "api-key: dev-key" "http://127.0.0.1:26333/collections/<collection>/snapshots/upload" -F snapshot=@corpus.snapshot
```

## Run (network cable out)

```bash
llama-server -m apertus-8b-Q4_K_M.gguf --alias apertus-v1-5-8b -ngl 99 -c 4096 --jinja --port 8080
cd knowledge-api && uv run knowledge-api serve                      # :8030 (or skip it, see below)
cd detection-transcription && python src/server.py                  # :8001, STT_BACKEND=whisper
cd tts-api && uv sync --extra piper && uv run uvicorn --factory tts_api.main:app_factory --app-dir src --port 8000
cd answer-engine && uv run answer-engine serve                       # :8040
python offline/check_offline.py --probe                             # every endpoint local and answering
```

No corpus restored yet? `ANSWER_ENGINE_RETRIEVAL__BACKEND=static` makes answer-engine answer from the Evals fact
sheet (`Evals/facts.md`) without knowledge-api. It is fewer sources, but it is fully local and enough for the demo.

`--jinja` makes llama-server use the model's chat template, which the answer-engine's tool calls need.
`--alias` is the model name the services send (`LLM_NAME`), so no config file changes. Ollama works as well
(`LLM_BASE_URL=http://127.0.0.1:11434/v1`, model created under the same name), but llama-server is the tested
recommendation for tool calling.

[check_offline.py](check_offline.py) is the proof for the demo. It reads the configuration and fails if any
endpoint points outside the machine (loopback, private network or a container name only), if a cloud key is
set, if Speech-in would use the Nemotron job, or if Hugging Face downloads are allowed. With `--probe` it also
calls each service's health route and lists the model the LLM server serves.

## What you give up (say it in the demo)

- **8B instead of 70B for composing.** Answers are shorter and more often fall back to the safe template. The
  answer-engine's checks (sources, amounts, dialect) still run, so a weak answer is caught and not shown. We have
  not run the Evals on the 4-bit model: do that before quoting numbers.
- **Swiss German recognition.** Without the Nemotron job, Swiss German uses whisper-large-v3: 17.2 % WER on the
  CSS clips against 14.4 % for Nemotron ([dialect fairness](../detection-transcription/DIALECT_FAIRNESS.md)).
  The read-back confirmation covers this: amounts and negations are confirmed before they are used.
- **Voices.** Piper's SwissDial voices are CC-BY-NC, so they are for the demo and research only. A production
  air-gapped install needs a voice licensed for commercial use (or one trained on licensed recordings).
- **Speed.** One user at a time: a CPU whisper pass plus 8B generation on a laptop GPU. The hosted variant's
  load-test numbers ([loadtest](../loadtest/README.md)) do not apply here.
- **Corpus freshness.** The local corpus is a snapshot. Re-import the dump and the supplements when the BAG or the
  cantons publish next year's figures.

**Not verified:** llama.cpp's Apertus support and the GGUF builds are recent and from third parties. The
Apertus v1.5 conversion assumes it keeps the v1 architecture. This folder was written without running the full
air-gapped stack end to end on the laptop: the configuration check is tested, the model downloads are not.
