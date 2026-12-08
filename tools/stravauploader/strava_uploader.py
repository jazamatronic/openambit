#!/usr/bin/env python3

"""Upload fit/tcx/gpx files to Strava (API v3).

Credentials and tokens are kept in AUTH_FILE (default ~/.openambit/strava_auth.json,
mode 600, outside the git tree). The access token is refreshed automatically with the
refresh token; a browser login is only needed the first time or if access is revoked.

First use:
    strava_uploader.py --setup        # asks for your Strava API app Client ID / Secret
then:
    strava_uploader.py [--done-dir DIR] FILE [FILE ...]
"""

import argparse
import getpass
import json
import os
import shutil
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlencode, urlparse, parse_qs

import requests

API_URL = 'https://www.strava.com/api/v3'
OAUTH_URL = 'https://www.strava.com/oauth'
AUTH_FILE = os.path.expanduser(os.environ.get('STRAVA_AUTH_FILE', '~/.openambit/strava_auth.json'))
HTTP_PORT = 8982
REDIRECT_URI = 'http://localhost:{}/exchange_token'.format(HTTP_PORT)
AUTH_TIMEOUT = 300      # seconds to complete the browser login
POLL_TIMEOUT = 120      # seconds to wait for Strava to process an upload
MAX_UPLOADS = 25        # per run, to stay within Strava's 15 min request rate limit
REQUEST_TIMEOUT = 60
EXTENSIONS = ('fit', 'tcx', 'gpx', 'fit.gz', 'tcx.gz', 'gpx.gz')


class AuthError(Exception):
    pass


def json_or_text(r):
    try:
        return r.json()
    except ValueError:
        return {'message': r.text[:200]}


class Auth:
    """Strava OAuth credentials and tokens, persisted in a JSON file"""

    def __init__(self, path=AUTH_FILE):
        self.path = path
        self.data = {}
        if os.path.isfile(path):
            with open(path) as f:
                self.data = json.load(f)

    def save(self):
        os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
        tmp = self.path + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    def setup(self, client_id=None, client_secret=None):
        print('Strava API application settings: https://www.strava.com/settings/api')
        print('Its "Authorization Callback Domain" must be: localhost')
        try:
            client_id = client_id or input('Client ID: ').strip()
            client_secret = client_secret or getpass.getpass('Client Secret: ').strip()
        except EOFError:
            raise AuthError('--setup needs an interactive terminal to ask for the Client ID and Secret')
        if not client_id.isdigit() or not client_secret:
            raise AuthError('Invalid Client ID or Client Secret')
        self.data = {'client_id': int(client_id), 'client_secret': client_secret}
        self.save()
        print('Saved to {}'.format(self.path))
        self.authorize()

    def _check_client(self):
        if not self.data.get('client_id') or not self.data.get('client_secret'):
            raise AuthError('No Strava API credentials in {}, run: {} --setup'.format(
                self.path, sys.argv[0]))

    def _token_request(self, params):
        params = dict(params, client_id=self.data['client_id'],
                      client_secret=self.data['client_secret'])
        r = requests.post(OAUTH_URL + '/token', data=params, timeout=REQUEST_TIMEOUT)
        resp = json_or_text(r)
        if r.status_code != 200 or 'access_token' not in resp:
            raise AuthError('Token request failed ({}): {}'.format(
                r.status_code, resp.get('message', resp)))
        self.data['access_token'] = resp['access_token']
        self.data['refresh_token'] = resp['refresh_token']
        self.data['expires_at'] = resp['expires_at']
        athlete = resp.get('athlete')
        if athlete:
            self.data['athlete'] = '{} {}'.format(athlete.get('firstname', ''), athlete.get('lastname', '')).strip()
        self.save()

    def refresh(self):
        self._token_request({'grant_type': 'refresh_token',
                             'refresh_token': self.data['refresh_token']})

    def authorize(self):
        """Browser login: Strava redirects to a local HTTP server with the code"""
        self._check_client()
        url = OAUTH_URL + '/authorize?' + urlencode({
            'client_id': self.data['client_id'],
            'redirect_uri': REDIRECT_URI,
            'response_type': 'code',
            'approval_prompt': 'auto',
            'scope': 'activity:write',
        })
        result = {}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                query = parse_qs(urlparse(self.path).query)
                if 'code' in query or 'error' in query:
                    result.update({k: v[0] for k, v in query.items()})
                    msg = 'Strava access denied, you can close this page' if 'error' in query \
                        else 'Strava access granted, you can close this page'
                    self.send_response(200)
                else:
                    # Unrelated request (e.g. /favicon.ico): ignore, keep waiting
                    msg = 'Not found'
                    self.send_response(404)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.end_headers()
                self.wfile.write((msg + '\n').encode('utf-8'))

            def log_message(self, *args):
                pass

        httpd = HTTPServer(('127.0.0.1', HTTP_PORT), Handler)
        httpd.timeout = 1
        print('Open this URL to allow uploads to Strava:\n  {}'.format(url))
        try:
            webbrowser.open(url)
        except Exception:
            pass
        deadline = time.time() + AUTH_TIMEOUT
        try:
            while not result and time.time() < deadline:
                httpd.handle_request()
        finally:
            httpd.server_close()

        if not result:
            raise AuthError('No answer from the browser login within {} s'.format(AUTH_TIMEOUT))
        if 'error' in result:
            raise AuthError('Strava login refused: {}'.format(result['error']))
        if 'activity:write' not in result.get('scope', ''):
            raise AuthError('"Upload your activities" permission was not granted')
        self._token_request({'grant_type': 'authorization_code', 'code': result['code']})
        print('Strava access granted{}'.format(
            ' for ' + self.data['athlete'] if self.data.get('athlete') else ''))

    def access_token(self, force_refresh=False):
        """Valid access token, refreshed or re-authorized when needed"""
        self._check_client()
        if not force_refresh and self.data.get('access_token') \
                and self.data.get('expires_at', 0) > time.time() + 60:
            return self.data['access_token']
        if self.data.get('refresh_token'):
            try:
                self.refresh()
                return self.data['access_token']
            except AuthError as e:
                print('{}, new login needed'.format(e))
        self.authorize()
        return self.data['access_token']


def upload(path, token):
    """Upload one file. Return (status, message), status in ok, duplicate, auth, error"""
    name = os.path.basename(path)
    ext = next((e for e in EXTENSIONS if name.endswith('.' + e)), None)
    if not ext:
        return ('error', 'extension must be one of ' + ', '.join(EXTENSIONS))

    headers = {'Authorization': 'Bearer ' + token}
    with open(path, 'rb') as f:
        r = requests.post(API_URL + '/uploads', headers=headers, data={'data_type': ext},
                          files={'file': f}, timeout=REQUEST_TIMEOUT)
    resp = json_or_text(r)
    if r.status_code == 401:
        return ('auth', resp.get('message', ''))
    if r.status_code == 429:
        return ('error', 'Strava rate limit reached, try again in 15 minutes')
    if r.status_code not in (200, 201):
        return ('error', 'HTTP {}: {}'.format(r.status_code, resp.get('message', resp)))

    deadline = time.time() + POLL_TIMEOUT
    while True:
        if resp.get('error'):
            if 'duplicate' in resp['error'].lower():
                return ('duplicate', resp['error'])
            return ('error', resp['error'])
        if resp.get('activity_id'):
            return ('ok', 'https://www.strava.com/activities/{}'.format(resp['activity_id']))
        if time.time() > deadline:
            return ('error', 'still processing after {} s, check Strava'.format(POLL_TIMEOUT))
        time.sleep(2)
        r = requests.get('{}/uploads/{}'.format(API_URL, resp['id']), headers=headers,
                         timeout=REQUEST_TIMEOUT)
        if r.status_code == 401:
            return ('auth', 'token rejected while processing')
        resp = json_or_text(r)


def main():
    parser = argparse.ArgumentParser(description='Upload fit/tcx/gpx files to Strava')
    parser.add_argument('files', nargs='*', help='Files to upload')
    parser.add_argument('-l', '--logs', nargs='+', default=[], help='Files to upload (same as positional)')
    parser.add_argument('--done-dir', help='Move uploaded (or already on Strava) files here')
    parser.add_argument('--setup', action='store_true', help='Enter Strava API credentials and log in')
    parser.add_argument('--login', action='store_true', help='Log in again in the browser')
    parser.add_argument('--client-id', help='With --setup: Strava API Client ID')
    parser.add_argument('--client-secret', help=argparse.SUPPRESS)
    args = parser.parse_args()

    auth = Auth()
    try:
        if args.setup:
            auth.setup(args.client_id, args.client_secret)
        elif args.login:
            auth.authorize()
    except AuthError as e:
        print('Error: {}'.format(e))
        return 1

    files = args.files + args.logs
    if not files:
        return 0

    errors = 0
    for i, path in enumerate(files):
        if i == MAX_UPLOADS:
            print('{} files uploaded, stopping to respect Strava rate limit: run again later'.format(MAX_UPLOADS))
            errors += 1
            break
        print('Upload {}'.format(path))
        try:
            status, msg = upload(path, auth.access_token())
            if status == 'auth':
                status, msg = upload(path, auth.access_token(force_refresh=True))
        except AuthError as e:
            print('  Error: {}'.format(e))
            return 1
        except (OSError, requests.RequestException) as e:
            status, msg = 'error', str(e)
        print('  {}: {}'.format(status, msg))

        if status in ('ok', 'duplicate'):
            if args.done_dir:
                os.makedirs(args.done_dir, exist_ok=True)
                shutil.move(path, os.path.join(args.done_dir, os.path.basename(path)))
        else:
            errors += 1

    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
