#!/bin/sh
# Speech-in for `make dev` (Procfile): STT_BACKEND=scribe-only on :8001, no local model (ElevenLabs Scribe
# transcribes and identifies the language; see detection-transcription/technical_report.md).
#
# The ElevenLabs key: the environment wins, then detection-transcription/.env (read by Speech-in itself); else it
# is read here from tts-api/.env, the repo's one ElevenLabs key file, into this process's environment only. It is
# never copied to another file, printed or logged.
set -eu
cd "$(dirname "$0")/../detection-transcription"

# (an empty `ELEVENLABS_API_KEY=` line, as copied from .env.example, counts as no key)
if [ -z "${ELEVENLABS_API_KEY:-}" ] && ! grep -qs '^[[:space:]]*ELEVENLABS_API_KEY[[:space:]]*=[[:space:]]*[^[:space:]#]' .env \
   && [ -f ../tts-api/.env ]; then
  ELEVENLABS_API_KEY=$(sed -n 's/^[[:space:]]*ELEVENLABS_API_KEY[[:space:]]*=[[:space:]]*//p' ../tts-api/.env \
    | tail -n 1 | sed -e 's/[[:space:]]*$//' -e 's/^["'\'']//' -e 's/["'\'']$//')
  export ELEVENLABS_API_KEY
fi
[ -n "${ELEVENLABS_API_KEY:-}" ] || echo "no ElevenLabs key (environment, detection-transcription/.env or tts-api/.env): every request gets 503" >&2

export STT_BACKEND="${STT_BACKEND:-scribe-only}"
export SPEECH_IN_PORT="${SPEECH_IN_PORT:-8001}"

# The optional laptop dialect classifier (detection-transcription/README.md, "Dialect classifier"): only when its
# trained head is there does Speech-in need faster-whisper (CPU encoder, ~486 MB of weights downloaded on first use).
head="${DIALECT_HEAD:-models/dialect_classifier_${DIALECT_ENCODER:-whisper-small}.npz}"
classifier=""
if [ -f "$head" ] && [ "${DIALECT_CLASSIFIER:-on}" != "off" ]; then
  classifier="--with faster-whisper==1.2.1 --with ctranslate2==4.9.1"
fi

# requirements.txt pins CUDA wheels: run with exactly what scribe-only needs
# shellcheck disable=SC2086  # $classifier is a list of uv options
exec uv run --no-project --python 3.12 --with av==19.0.2 --with "numpy<2.6" --with starlette==1.10.0 \
  --with uvicorn==0.55.0 --with python-multipart $classifier --with-editable ../config python src/server.py
