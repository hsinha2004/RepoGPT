#!/usr/bin/env bash
# Creates RepoGPT's local model "repogpt-qwen3.5" in Ollama (downloads 3.3 GB the first time).
set -euo pipefail
cd "$(dirname "$0")"
base=qwen3.5:4b

ollama pull "$base"
full=$(mktemp)
trap 'rm -f "$full"' EXIT
# The first FROM line is the language part, the second one the image part.
ollama show --modelfile "$base" | tr -d '\r' | awk '/^FROM / { print; exit }' > "$full"
[ -s "$full" ] || { echo "Ollama did not show the files of $base." >&2; exit 1; }
tr -d '\r' < Modelfile >> "$full"
ollama create repogpt-qwen3.5 -f "$full"
