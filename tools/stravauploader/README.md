This script upload your logs to Strava website using Strava API v3.

Installation
============

Needs Python 3 and the `requests` module.

Create your own application at https://www.strava.com/settings/api and set its
"Authorization Callback Domain" to `localhost`. Then run once:

    strava_uploader.py --setup

It asks for the application's Client ID and Client Secret, opens the Strava login page
in your browser and stores the credentials and tokens in `~/.openambit/strava_auth.json`
(mode 600, outside the git tree; override with `STRAVA_AUTH_FILE`). The access token is
then refreshed automatically: no new browser login is needed unless access is revoked
(`--login` forces one).

(Credentials used to be in a `config.py` file; it was removed and must not be re-added: secrets do not belong in git.)


Usage
=====

    strava_uploader.py [--done-dir DIR] FILE [FILE ...]
    strava_uploader.py -l FILE [FILE ...]

Valid files are *.fit, *.tcx and *.gpx (optionally .gz). With `--done-dir`, files uploaded
or already on Strava (duplicates) are moved to DIR. Exit status is 1 if any upload failed.

openambit workflow (tools/):

    convert_all_log_to_x.sh    # new ~/.openambit logs -> ~/.openambit/to_upload/*.gpx|tcx
    upload_strava.sh           # upload ~/.openambit/to_upload, move them to to_upload/uploaded


Git repository
==============

https://github.com/soutade/StravaUploader


Licence
=======

GNU GPL v3