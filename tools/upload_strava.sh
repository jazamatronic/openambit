#!/bin/sh

# Upload all GPX/TCX/FIT files in a directory to Strava.
# Files uploaded (or already on Strava) are moved to <dir>/uploaded.
#
# Usage: upload_strava.sh [DIR]     DIR default ~/.openambit/to_upload
# First use: see tools/stravauploader/README.md (strava_uploader.py --setup)

SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"

UPLOAD_DIR="${1:-$HOME/.openambit/to_upload}"
echo "UPLOAD_DIR = $UPLOAD_DIR"

set --
for f in "$UPLOAD_DIR"/*.gpx "$UPLOAD_DIR"/*.tcx "$UPLOAD_DIR"/*.fit "$UPLOAD_DIR"/*.gz; do
    [ -f "$f" ] && set -- "$@" "$f"
done

if [ $# -eq 0 ]; then
    echo "Nothing to upload"
    exit 0
fi

exec python3 "$SCRIPT_DIR/stravauploader/strava_uploader.py" --done-dir "$UPLOAD_DIR/uploaded" "$@"
