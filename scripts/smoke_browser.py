#!/usr/bin/env python3
"""Check real Nuxt forms in a fresh Chromium session; never connect to external sites."""

import argparse
import secrets
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def smoke(ui, api):
    for url in (ui, api):
        parts = urlsplit(url)
        check(parts.scheme == 'http' and parts.hostname in ('127.0.0.1', 'localhost')
              and parts.username is None and parts.password is None and not parts.query
              and not parts.fragment and parts.path in ('', '/'), 'expected a local test stack')
    ui, api = ui.rstrip('/'), api.rstrip('/')
    dashboard = ui + '/dashboard/participant'
    name = 'UI' + secrets.token_hex(6)
    email = f'{name.lower()}@example.test'
    password = 'Aa1-' + secrets.token_urlsafe(24)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(service_workers='block')
        allowed = {urlsplit(u).netloc for u in (ui, api)}
        context.route('**/*', lambda route: route.continue_()
                      if urlsplit(route.request.url).netloc in allowed else route.abort())
        page = context.new_page()
        logs = []
        page.on('console', lambda msg: logs.append(msg.text))
        def endpoint(path):
            return lambda res: res.url == api + path and res.request.method != 'OPTIONS'

        with page.expect_response(endpoint('/csrf-token')) as first:
            page.goto(ui + '/register')
        check(first.value.ok, 'register form could not get CSRF token')
        csrf = first.value.json()['csrf_token']
        page.get_by_placeholder('Введите имя').fill(name)
        page.get_by_placeholder('Введите Фамилию').fill('Participant')
        page.get_by_placeholder('Email').fill(email)
        page.get_by_placeholder('Пароль').fill(password)
        with page.expect_response(endpoint('/csrf-token')) as login_csrf, page.expect_response(endpoint('/register')) as registered:
            page.locator('form button[type=submit]').click()
        check(registered.value.status == 200, 'registration failed')
        page.wait_for_url(ui + '/login')
        check(login_csrf.value.ok, 'login form could not get CSRF token')
        check(not any(c['name'] == 'token' for c in context.cookies()),
              'unexpected session before entering credentials')
        page.get_by_placeholder('Email').fill(email)
        page.get_by_placeholder('Пароль').fill(password)
        with page.expect_response(endpoint('/profile')) as profile, page.expect_response(endpoint('/login')) as login:
            page.locator('form button[type=submit]').click()
        check(login.value.status == profile.value.status == 200, 'login or profile failed')
        got = profile.value.json()
        check(got.get('id') == login.value.json().get('id') and got.get('email') == email
              and got.get('name') == name and got.get('role') == 'participant', 'wrong profile')
        def expect_dashboard(tab):
            tab.wait_for_url(dashboard)
            tab.get_by_role('heading', name='Личный кабинет участника').wait_for()

        expect_dashboard(page)
        session = next(c for c in context.cookies() if c['name'] == 'token')
        check(session['httpOnly'], 'session cookie should be HTTP-only')
        # New documents must restore the real session from the HttpOnly cookie.
        with page.expect_response(endpoint('/profile')) as reloaded:
            page.reload()
        check(reloaded.value.ok and reloaded.value.json().get('id') == got['id'],
              'profile did not restore after reload')
        expect_dashboard(page)
        fresh_tab = context.new_page()
        fresh_tab.on('console', lambda msg: logs.append(msg.text))
        with fresh_tab.expect_response(endpoint('/profile')) as opened:
            fresh_tab.goto(dashboard)
        check(opened.value.ok and opened.value.json().get('id') == got['id'],
              'profile did not restore on direct dashboard entry')
        expect_dashboard(fresh_tab)

        # Exercise failures only on this browser's logout POST, not the live API.
        signout = fresh_tab.get_by_role('button', name='Выйти', exact=True).first
        banner = fresh_tab.get_by_role('alert')
        def unavailable_logout(route):
            route.fulfill(
                status=503, headers={'Access-Control-Allow-Origin': ui,
                                     'Access-Control-Allow-Credentials': 'true'}, body='Unavailable')

        fresh_tab.route(api + '/logout', unavailable_logout)
        with fresh_tab.expect_response(endpoint('/logout')) as unavailable:
            signout.click()
        check(unavailable.value.status == 503, 'expected a server-side logout failure')
        banner.get_by_text('Не удалось подтвердить выход.', exact=False).wait_for()
        expect_dashboard(fresh_tab)
        fresh_tab.unroute(api + '/logout')
        fresh_tab.route(api + '/logout', lambda r: r.abort('failed'))
        with fresh_tab.expect_event('requestfailed', predicate=lambda req: req.url == api + '/logout'):
            banner.get_by_role('button', name='Повторить выход').click()
        banner.get_by_role('button', name='Повторить выход').wait_for()
        expect_dashboard(fresh_tab)
        fresh_tab.unroute(api + '/logout')

        # On mobile, the visible DOM can be covered by the fixed menu/backdrop.
        # Click through the real menu and retry button without forcing either click.
        fresh_tab.set_viewport_size({'width': 390, 'height': 844})
        menu = fresh_tab.get_by_role('button', name='Меню', exact=True)
        menu.click()
        expect(menu).to_have_attribute('aria-expanded', 'true')
        fresh_tab.route(api + '/logout', unavailable_logout)
        with fresh_tab.expect_response(endpoint('/logout')) as mobile_unavailable:
            fresh_tab.get_by_role('button', name='Выход', exact=True).click()
        check(mobile_unavailable.value.status == 503, 'expected a mobile logout failure')
        expect(menu).to_have_attribute('aria-expanded', 'false')
        expect_dashboard(fresh_tab)
        fresh_tab.unroute(api + '/logout')
        with fresh_tab.expect_response(endpoint('/logout')) as signed_out:
            banner.get_by_role('button', name='Повторить выход').click()
        check(signed_out.value.ok, 'logout failed')
        fresh_tab.wait_for_url(ui + '/login')
        with page.expect_response(endpoint('/profile')) as after_logout:
            page.reload()
        check(after_logout.value.status == 401, 'session still present after logout')
        page.wait_for_url(ui + '/login')
        page.locator('form button[type=submit]').wait_for()

        check(not any(value in line for value in (name, email, password, csrf, session['value'])
                      for line in logs), 'authentication details appeared in the browser console')
        browser.close()
    print('PASS: Chromium register → login → profile, reload, new tab, desktop/mobile logout failures and successful retry')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ui', required=True)
    parser.add_argument('--api', required=True)
    args = parser.parse_args()
    smoke(args.ui, args.api)
