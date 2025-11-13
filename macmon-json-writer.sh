#!/usr/bin/env bash
set -euo pipefail

# Continuously write macmon JSON to a file for the Dockerized exporter to read.
# Env:
#   MACMON_BIN        - path to macmon (default: macmon)
#   MACMON_JSON_PATH  - output JSON file (default: $PWD/macmon.json)
#   MACMON_INTERVAL   - seconds between samples (default: 5)

MACMON_BIN="${MACMON_BIN:-macmon}"
MACMON_JSON_PATH="${MACMON_JSON_PATH:-$(pwd)/macmon.json}"
MACMON_INTERVAL="${MACMON_INTERVAL:-5}"

echo "Writing macmon JSON to: ${MACMON_JSON_PATH} (every ${MACMON_INTERVAL}s)"
echo "Using macmon binary: ${MACMON_BIN}"

mkdir -p "$(dirname "${MACMON_JSON_PATH}")"

while true; do
  TMP_FILE="${MACMON_JSON_PATH}.tmp"
  if "${MACMON_BIN}" pipe -s 1 --soc-info >"${TMP_FILE}" 2>/dev/null; then
    mv "${TMP_FILE}" "${MACMON_JSON_PATH}"
  else
    echo "macmon command failed; will retry" >&2
    rm -f "${TMP_FILE}" || true
  fi
  sleep "${MACMON_INTERVAL}"
done

