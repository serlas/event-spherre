#!/usr/bin/env python3
"""Exercise the browser's cookie-based API flow on a disposable local stack."""

import argparse
import http.cookiejar
import json
import secrets
import sys
from urllib import error, parse, request


class NoRedirects(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check(condition, message):
    if not condition:
        raise ValueError(message)


def smoke(api):
    url = parse.urlsplit(api)
    check(url.scheme == 'http' and url.hostname in ('localhost', '127.0.0.1', '::1')
          and url.username is None and url.password is None and not url.query
          and not url.fragment and url.path in ('', '/'),
          'use a disposable API on an HTTP loopback address')
    jar = http.cookiejar.CookieJar()
    client = request.build_opener(request.ProxyHandler({}), NoRedirects(),
                                  request.HTTPCookieProcessor(jar))

    def call(path, body=None, csrf=None):
        headers = {'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        if csrf:
            headers['X-CSRF-Token'] = csrf
        req = request.Request(api.rstrip('/') + path, headers=headers,
                              data=None if body is None else json.dumps(body).encode())
        try:
            with client.open(req, timeout=10) as res:
                check(res.status == 200, f'{path}: expected HTTP 200, got {res.status}')
                return json.load(res)
        except error.HTTPError as exc:
            raise ValueError(f'{path}: expected HTTP 200, got {exc.code}') from None

    csrf = call('/csrf-token').get('csrf_token')
    check(csrf and any(c.name == 'csrf_token' for c in jar), 'missing CSRF token or cookie')
    user = {'name': 'Smoke', 'surname': 'Participant', 'role': 'participant',
            'email': f'smoke-{secrets.token_hex(12)}@example.test'}
    password = 'Aa1-' + secrets.token_urlsafe(24)
    call('/register', {**user, 'password': password}, csrf)
    login = call('/login', {'email': user['email'], 'password': password}, csrf)
    check(type(login.get('id')) is int and login['id'] > 0, 'login returned no valid user ID')
    check(any(c.name == 'token' and c.value for c in jar), 'login did not set a session cookie')
    profile = call('/profile')
    check(all(profile.get(k) == v for k, v in {**user, 'id': login['id']}.items()),
          'profile does not match the newly registered participant')
    check(not ({'password', 'salt'} & profile.keys()), 'profile included private auth fields')
    print('PASS: register → login → profile (session cookie and persisted user fields)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api', required=True, help='loopback URL; creates one test participant')
    try:
        smoke(parser.parse_args().api)
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(f'FAIL: {exc}')
