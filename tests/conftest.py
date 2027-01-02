"""Test setup: serves the app page, mocks Yahoo Finance and collects page errors.

Everything here is fictional test data. No real portfolio is used.
"""
import functools
import http.server
import json
import math
import os
import threading
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WWW = ROOT / 'app/src/main/assets/www'
FIX = Path(__file__).parent / 'fixtures'
AXE = os.environ.get('AXE_JS', str(ROOT / 'node_modules/axe-core/axe.min.js'))

SEARCH = {
    'delta': [{'symbol': 'DELT.AS', 'longname': 'Delta Foods', 'exchDisp': 'Amsterdam', 'quoteType': 'EQUITY'}],
    'alpha': [{'symbol': 'ALPH', 'longname': 'Alpha Devices', 'exchDisp': 'NASDAQ', 'quoteType': 'EQUITY'}],
    'world': [{'symbol': 'WRLD.AS', 'longname': 'World Index Fund ETF', 'exchDisp': 'Amsterdam', 'quoteType': 'ETF'}],
    'bitcoin': [{'symbol': 'BTC-USD', 'shortname': 'Bitcoin USD', 'exchDisp': 'CCC', 'quoteType': 'CRYPTOCURRENCY'}],
    'small': [{'symbol': 'SMAL', 'longname': 'Small US Widgets', 'exchDisp': 'NYSE', 'quoteType': 'EQUITY'}],
}


def chart(symbol):
    """A smooth fictional price series for any symbol, two years of weekdays."""
    seed = sum(map(ord, symbol))
    t0, ts, close = 1_703_000_000, [], []
    for i in range(500):
        ts.append(t0 + i * 86400 * 7 // 5)
        close.append(round(50 + seed % 40 + 10 * math.sin(i / 25 + seed) + i * 0.02, 4))
    cur = 'EUR' if '.' in symbol else 'USD'
    return {'chart': {'result': [{'meta': {'currency': cur, 'gmtoffset': 0, 'longName': f'{symbol} test', 'exchangeName': 'TEST'},
                                  'timestamp': ts, 'indicators': {'quote': [{'close': close}]}}], 'error': None}}


@pytest.fixture(scope='session')
def server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WWW))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_port}/index.html'
    srv.shutdown()


@pytest.fixture(scope='session')
def browser():
    with sync_playwright() as p:
        exe = os.environ.get('CHROME')
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        yield b
        b.close()


class App:
    """A phone-sized page with helpers. `errors` collects JavaScript errors."""

    def __init__(self, page, url):
        self.page, self.url, self.errors = page, url, []
        self.menu = lambda: self.page.click('#dk-m' if self.page.is_visible('#dk-m') else '#menu')
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.route('**/query1.finance.yahoo.com/v8/finance/chart/**', self._chart)
        page.route('**/query2.finance.yahoo.com/v1/finance/search**', self._search)
        page.route('**/financialmodelingprep.com/image-stock/**', self._logo)
        page.route('**/query.wikidata.org/sparql**', self._sparql)
        page.route('**/www.wikidata.org/w/api.php**', lambda r: r.fulfill(status=200, content_type='application/json', body='{"search":[]}'))
        page.route('**/commons.wikimedia.org/wiki/Special:FilePath/**', self._png)
        # Market layer, market mood and feedback. market=None means the layer is not published (404).
        self.market, self.posts = None, []
        page.route('**/raw.githubusercontent.com/**', self._market)
        page.route('**/api.alternative.me/**', lambda r: r.fulfill(status=200, content_type='application/json',
                   body='{"data":[{"value":"44","value_classification":"Fear","timestamp":"1767139200"}]}'))
        page.route('**/fred.stlouisfed.org/**', lambda r: r.fulfill(status=200, body='observation_date,VIXCLS\n2026-12-30,17.2\n'))
        page.route('**/*.supabase.co/**', lambda r: (self.posts.append(r.request.post_data), r.fulfill(status=201, body='')))

    def _market(self, route):
        name = route.request.url.split('/market/v1/')[-1].split('?')[0]
        body = (self.market or {}).get(name)
        route.fulfill(status=200 if body else 404, content_type='application/json', body=json.dumps(body) if body else '')

    def _chart(self, route):
        sym = route.request.url.split('/chart/')[1].split('?')[0]
        route.fulfill(status=200, content_type='application/json', body=json.dumps(chart(sym)))

    PNG = 'iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAFklEQVR4nGNk+M9AEmAiTfmohtGQAQBTDAEfvG7ULQAAAABJRU5ErkJggg=='

    def _png(self, route):
        import base64
        route.fulfill(status=200, content_type='image/png', body=base64.b64decode(self.PNG))

    def _sparql(self, route):
        # Only Alpha Devices has a logo on Wikidata in this fictional world.
        b = [{'isin': {'value': 'XS0000000018'}, 'logo': {'value': 'http://commons.wikimedia.org/wiki/Special:FilePath/Alpha%20logo.svg'}}]
        route.fulfill(status=200, content_type='application/json', body=json.dumps({'results': {'bindings': b}}))

    def _logo(self, route):
        # A 16x16 PNG for ALPH only; every other logo is missing, so the initials show.
        if 'GAMMA' in route.request.url:
            import base64
            route.fulfill(status=200, content_type='image/png', body=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAFklEQVR4nGNk+M9AEmAiTfmohtGQAQBTDAEfvG7ULQAAAABJRU5ErkJggg=='))
        else:
            route.fulfill(status=404, body='')

    def _search(self, route):
        q = route.request.url.split('q=')[1].split('&')[0].lower()
        quotes = next((v for k, v in SEARCH.items() if k in q), [])
        route.fulfill(status=200, content_type='application/json', body=json.dumps({'quotes': quotes}))

    def start(self, consent=None, pack=False):
        """Open the app fresh. consent: None (ask), 'yes' or 'no'. pack: preload the test pack."""
        p = self.page
        p.goto(self.url)
        p.evaluate('localStorage.clear()')
        if consent:
            p.evaluate(f"localStorage.setItem('pc-consent', JSON.stringify('{consent}'))")
        if pack:
            p.evaluate("t => localStorage.setItem('pc-pack', t)", (FIX / 'pack.json').read_text())
        p.reload()
        p.wait_for_timeout(400)
        return self

    def rows(self):
        return self.page.evaluate("[...document.querySelectorAll('#rows .a')].filter(x => !x.hidden).length")

    def upload(self, kind, file):
        p = self.page
        if kind == 'pack':  # hidden in the MVP, still importable by code
            with p.expect_file_chooser() as fc:
                p.evaluate("setTimeout(() => __t.imp('pack'))")
            fc.value.set_files(str(FIX / file))
            p.wait_for_timeout(400)
            return
        if p.is_visible('#onb') and kind == 'file':
            opener = '#onb [data-first=file]'
        else:
            p.click('#imp')
            opener = f'[data-i={kind}]'
        if self.page.evaluate("JSON.parse(localStorage.getItem('pc-consent'))") is None:
            p.click(opener)  # the privacy question comes first, then the file chooser
            with p.expect_file_chooser() as fc:
                p.click('[data-c=no]')
        else:
            with p.expect_file_chooser() as fc:
                p.click(opener)
        fc.value.set_files(str(FIX / file))
        p.wait_for_timeout(400)

    def axe(self):
        self.page.add_script_tag(path=AXE)
        return self.page.evaluate("axe.run(document, {runOnly: ['wcag2a', 'wcag2aa']}).then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).slice(0, 3).join(', ')))")


@pytest.fixture
def app(browser, server):
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, color_scheme='dark')
    page = ctx.new_page()
    a = App(page, server)
    yield a
    assert not a.errors, f'JavaScript errors: {a.errors}'
    ctx.close()
