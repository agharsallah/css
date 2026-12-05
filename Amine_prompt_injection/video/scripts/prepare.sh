#!/usr/bin/env bash
# Copies the CSS test recordings used in the film into public/audio (git-ignored: the originals are tracked in research/).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p public/audio
for n in 02_basel_frage02 07_wallis_frage07 10_innerschweiz_frage10; do
  cp "../../research/input-data/data/$n.wav" "public/audio/$n.wav"
done
echo "audio ready: $(ls public/audio | tr '\n' ' ')"
