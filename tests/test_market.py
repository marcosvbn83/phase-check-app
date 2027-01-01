"""Step A: weekly market layer in the app, Mayer multiple, MVRV, market mood, sources and feedback. Fictional data."""
import re

from market_fixture import layer


def boot(app, **kw):
    app.market = layer()
    app.start(consent='no', pack=True, **kw)
    app.page.wait_for_function("document.querySelector('#mood') && !document.querySelector('#mood').hidden", timeout=8000)
    app.page.wait_for_timeout(300)
    return app


def open_alpha(app):
    app.page.click('#rows .a:has-text("Alpha Devices")')
    app.page.wait_for_selector('#v-b .tabs')


def test_layer_replaces_pack_figures(app):
    boot(app)
    p = app.page
    assert 'New' in p.inner_text('#rows .a:has-text("Alpha Devices")')
    open_alpha(app)
    p.click('#tb-f')
    t = p.inner_text('#tp-f')
    assert 'Trailing price to earnings' in t
    assert re.search(r'Results: SEC 10-Q for the quarter ended 30 Sep\w* 2026, filed 30 Oct', t), t
    assert 'Sales up 13% in a year' in t
    d = p.evaluate("__t.all().find(x => x.key == 'ALPH')")
    assert d['mk']['form'] == '10-Q' and d['now'] > 0 and len(d['h']) >= 2
    assert 'Results' in p.inner_text('#s-an')


def test_without_layer_the_pack_still_works(app):
    app.start(consent='no', pack=True)
    app.page.wait_for_timeout(3500)
    d = app.page.evaluate("__t.all().find(x => x.key == 'ALPH')")
    assert d['m'] == 'Trailing price to earnings' and 'mk' not in d
    open_alpha(app)
    assert 'analysis pack of' in app.page.inner_text('#tp-f')


def test_mood_mayer_and_disclaimer(app):
    boot(app)
    p = app.page
    assert 'Stock market mood' in p.inner_text('#mood')
    assert 'Fear & Greed' not in p.inner_text('#mood')  # no crypto held
    open_alpha(app)
    p.click('#tb-c')
    c = p.inner_text('#tp-c')
    assert 'Mayer multiple' in c and '200-day average' in c
    assert 'Study use only' in c and 'Report a data problem' in c


def test_crypto_gets_fear_greed_and_mvrv(app):
    app.market = layer()
    app.start(consent='no', pack=True)
    app.page.evaluate("localStorage.setItem('pc-sym', JSON.stringify({GAMM: 'BTC-USD'}))")
    app.page.reload()
    app.page.wait_for_function("document.querySelector('#mood') && document.querySelector('#mood').textContent.includes('Greed')", timeout=8000)
    assert '44, fear' in app.page.inner_text('#mood')
    app.page.click('#rows .a:has-text("Gamma Bio")')
    app.page.click('#tb-c')
    assert 'MVRV' in app.page.inner_text('#tp-c')


def test_feedback_asks_first_sends_only_the_report_and_limits_to_one_a_day(app):
    boot(app)
    p = app.page
    open_alpha(app)
    p.click('#tb-f')
    p.click('#tp-f [data-fb]')
    p.click('#fbd button[type=submit]')
    assert 'Pick what looks wrong first' in p.inner_text('#fb-err')
    assert app.posts == []
    p.check('#fbd input[value=results]')
    assert p.inner_text('#fb-err') == ''
    p.fill('#fb-t', 'Revenue looks doubled')
    p.click('#fbd button[type=submit]')
    p.wait_for_timeout(300)
    assert "we'll check ALPH" in p.inner_text('#s-msg')
    assert p.is_visible('#s-msg'), 'the confirmation is visible on the holding page'
    assert len(app.posts) == 1
    sent = __import__('json').loads(app.posts[0])
    assert sent == {'sym': 'ALPH', 'item': 'results', 'note': 'Revenue looks doubled', 'app': 'web'}, 'only the report, never holdings'
    p.click('#tp-f [data-fb]')
    p.check('#fbd input[value=price]')
    p.click('#fbd button[type=submit]')
    p.wait_for_timeout(200)
    assert 'already reported' in p.inner_text('#s-msg')
    assert len(app.posts) == 1


def test_sources_page_and_accessibility(app):
    boot(app)
    p = app.page
    p.click('#menu')
    p.click('[data-page=how]')
    p.click('#hw-src summary')
    t = p.inner_text('#hw-src')
    assert 'SEC EDGAR' in t and 'alternative.me' in t and 'stay on this phone' in t
    assert p.is_visible('#hw-src svg.flow')
    assert app.axe() == []
    p.go_back()
    open_alpha(app)
    p.click('#tp-c [data-fb]')
    assert app.axe() == []
