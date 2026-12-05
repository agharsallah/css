#!/bin/sh
# The whole voicebot with one command: the same as `make up` (scripts/up.py); every option of it works here,
# e.g. `./run.sh --no-open`, `./run.sh --skip speech_in`, `./run.sh down`, `./run.sh open`.
exec python3 "$(dirname "$0")/scripts/up.py" "$@"
