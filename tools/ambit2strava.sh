#!/bin/bash

# Convert new openambit logs and upload them to Strava, in one go:
#   convert_all_log_to_x.sh  ~/.openambit/*.log -> ~/.openambit/to_upload/*.gpx|tcx
#   upload_strava.sh         ~/.openambit/to_upload -> Strava, then to_upload/uploaded
#
# Usage: ambit2strava.sh [-a]
#   -a  convert every log not converted yet (see convert_all_log_to_x.sh)
#
# The upload runs even if a conversion failed, so the logs that did convert (and any
# file left from an earlier failed upload) still go up. Exit status is 1 if either step failed.

SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"

echo "### Convert"
"$SCRIPT_DIR/convert_all_log_to_x.sh" "$@"
convert_status=$?

echo
echo "### Upload"
"$SCRIPT_DIR/upload_strava.sh"
upload_status=$?

echo
if [ $convert_status -ne 0 ] || [ $upload_status -ne 0 ]; then
    [ $convert_status -ne 0 ] && echo "Conversion had failures, see above"
    [ $upload_status -ne 0 ] && echo "Upload had failures, files left in ~/.openambit/to_upload are retried next run"
    exit 1
fi
echo "Done"
