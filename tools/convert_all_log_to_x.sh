#!/bin/bash

# Convert new openambit logs to GPX or TCX (see openambit2x.py), ready for upload_strava.sh
#
# Usage: convert_all_log_to_x.sh [-a] [LOG_DIR] [OUT_DIR]
#   LOG_DIR  default ~/.openambit
#   OUT_DIR  default LOG_DIR/to_upload
#   -a       convert every log not already converted, ignoring the last-converted marker
#
# Only logs newer than the last converted one are converted. The last converted log's
# date is kept in LOG_DIR/.last_converted_log. Without that marker (first run), only the
# newest log is converted, so the whole history is not uploaded again.
# A log is also skipped if its .gpx/.tcx is already in OUT_DIR or OUT_DIR/uploaded.

set -u

SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"

ALL=0
if [ "${1:-}" = "-a" ]; then
    ALL=1
    shift
fi

LOG_DIR="${1:-$HOME/.openambit}"
OUT_DIR="${2:-$LOG_DIR/to_upload}"
MARKER="$LOG_DIR/.last_converted_log"
echo "LOG_DIR = $LOG_DIR"
echo "OUT_DIR = $OUT_DIR"

mkdir -p "$OUT_DIR" || exit 1

# Log file names end with the date: log_<serial>_YYYY_MM_DD_hh_mm_ss.log
# The date (23 last chars) is the sort key, so logs from several watches stay in order.
log_key() {
    local name
    name="$(basename "$1")"
    echo "${name: -23}"
}

mapfile -t logs < <(
    for log in "$LOG_DIR"/log_*.log; do
        [ -f "$log" ] && printf '%s\t%s\n' "$(log_key "$log")" "$log"
    done | sort | cut -f2
)

if [ ${#logs[@]} -eq 0 ]; then
    echo "No logs in $LOG_DIR"
    exit 0
fi

last=""
if [ $ALL -eq 0 ]; then
    if [ -f "$MARKER" ]; then
        last="$(cat "$MARKER")"
        echo "Last converted log: $last"
    else
        echo "No $MARKER yet: converting the newest log only (use -a for all)"
        logs=("${logs[-1]}")
    fi
fi

converted=0
failed=0
for log in "${logs[@]}"; do
    key="$(log_key "$log")"
    if [ -n "$last" ] && [[ ! "$key" > "$last" ]]; then
        continue
    fi

    base="$(basename "$log" .log)"
    exists=0
    for f in "$OUT_DIR/$base".{gpx,tcx} "$OUT_DIR/uploaded/$base".{gpx,tcx}; do
        [ -f "$f" ] && exists=1
    done
    if [ $exists -eq 1 ]; then
        echo "$base: already converted, skipping"
    elif "$SCRIPT_DIR/openambit2x.py" "$log" --out "$OUT_DIR"; then
        converted=$((converted + 1))
    else
        echo "$base: conversion FAILED" >&2
        failed=$((failed + 1))
    fi

    # Advance the marker even on failure, so one bad log does not block the next ones
    if [ $ALL -eq 0 ]; then
        echo "$key" > "$MARKER"
    fi
done

echo "Converted $converted log(s) into $OUT_DIR, $failed failure(s)"
[ $failed -eq 0 ]
