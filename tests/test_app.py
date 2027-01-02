"""Regression tests. They run on every push, before the APK is built.

UC-1 is the main use case: a new user, just onboarded, adds a first stock.
"""
import json


def test_uc1_new_user_adds_first_stock(app):
    p = app.start()
    # First open goes straight to the empty state; the privacy question waits for a portfolio import
    assert not p.page.evaluate('dlg.open'), 'no privacy question before there is anything to keep'
    assert p.page.is_hidden('#imp'), 'the big Add button is enough on the empty screen'
    # Empty state: a clear first step, no toolbar
    assert p.page.inner_text('#h') == 'Start with your first asset'
    assert p.page.is_visible('#onb [data-first=add]')
    assert p.page.is_hidden('#bar')
    assert p.page.is_disabled('#refresh')
    # Add a stock by search
    p.page.click('#onb [data-first=add]')
    p.page.fill('#as-q', 'Delta')
    p.page.click('#as button')
    p.page.wait_for_selector('[data-add="DELT.AS"]')
    p.page.click('[data-add="DELT.AS"]')
    p.page.wait_for_timeout(800)
    assert p.rows() == 1
    assert p.page.eval_on_selector_all('#pf button', 'l => l.length') == 0  # one portfolio, no switcher
    assert 'Delta Foods' in p.page.inner_text('#rows')
    # Its page shows a chart from the (mocked) prices, and Back returns
    p.page.click('#rows .a')
    p.page.wait_for_timeout(300)
    assert p.page.is_visible('#view')
    assert p.page.query_selector('#v-b .plot svg') is not None, 'chart should be drawn after prices arrive'
    assert 'Matched to' in p.page.inner_text('#v-b')
    p.page.go_back()
    p.page.wait_for_timeout(200)
    assert p.page.is_hidden('#view') and p.rows() == 1


def test_pack_import_shows_portfolio(app):
    # Packs are hidden in the MVP; the import itself must keep working for existing phones.
    p = app.start(consent='no')
    p.page.evaluate("document.getElementById('imp').hidden = false")
    p.page.click('#imp')
    assert p.page.query_selector('#dlg-b [data-i=pack]') is None and p.page.query_selector('#settings [data-i=pack]') is None
    p.page.click('[data-x]')
    p.upload('pack', 'pack.json')
    assert 'loaded' in p.page.inner_text('#s-msg')
    assert p.rows() == 3
    assert 'usual price' in p.page.inner_text('#h')


def test_csv_import_keeps_positions_with_consent(app):
    p = app.start(consent='yes', pack=True)
    p.upload('file', 'portfolio.csv')
    review = p.page.inner_text('#dlg-b')
    assert 'Found 3' in review, 'cash line must be skipped'
    assert 'kept on this phone' in review
    p.page.fill('#r-name', 'Broker')
    p.page.click('[data-save]')
    p.page.wait_for_timeout(500)
    pos = json.loads(p.page.evaluate("localStorage.getItem('pc-pos')"))
    assert any(v.get('ALPH', {}).get('q') == 10 for v in pos.values())
    p.page.click('#h-alph')
    p.page.wait_for_timeout(300)
    p.page.click('#tb-f')
    assert 'Your position' in p.page.inner_text('#v-b')
    p.page.fill('.pe [name=a]', '90')
    p.page.click('.pe button')
    p.page.wait_for_timeout(300)
    assert p.page.get_attribute('#tb-f', 'aria-selected') == 'true', 'the chosen tab stays after saving'
    p.page.click('#tb-c')
    assert p.page.query_selector('.y.avg') is not None, 'average price line should show'
    # The eye hides amounts
    p.page.go_back()
    p.page.click('#eye')
    p.page.click('#h-alph')
    p.page.wait_for_timeout(300)
    p.page.click('#tb-f')
    assert 'Your position' not in p.page.inner_text('#v-b')


def test_csv_import_drops_positions_without_consent(app):
    p = app.start(consent='no', pack=True)
    p.upload('file', 'portfolio.csv')
    assert 'not kept' in p.page.inner_text('#dlg-b')
    p.page.click('[data-save]')
    p.page.wait_for_timeout(300)
    assert p.page.evaluate("localStorage.getItem('pc-pos')") in (None, '{}', '{"u0":{}}') or 'ALPH' not in p.page.evaluate("localStorage.getItem('pc-pos')")
    assert p.page.is_hidden('#eye')


def test_filters_search_and_clear(app):
    p = app.start(consent='no', pack=True)
    n = p.rows()
    tiles = p.page.locator('#dist [data-zn]')
    assert tiles.count() == 4 and [tiles.nth(i).get_attribute('data-zn') for i in range(4)] == ['na', 'below', 'usual', 'above'], 'four tiles in order N/A, Below, Usual, Above'
    assert p.page.locator('#dist [aria-pressed=true]').count() == 4, 'all tiles are on at the start'
    total = sum(int(tiles.nth(i).locator('b').inner_text()) for i in range(4))
    assert total == n, 'every holding falls in exactly one tile'
    on = next(i for i in range(4) if int(tiles.nth(i).locator('b').inner_text()) > 0)
    tiles.nth(on).click()
    assert p.rows() < n
    assert tiles.nth(on).get_attribute('aria-pressed') == 'false'
    assert p.page.is_visible('#lh-clr') and 'shown' in p.page.inner_text('#lh-t')
    for i in range(4):
        if tiles.nth(i).get_attribute('aria-pressed') == 'true':
            tiles.nth(i).click()
    assert p.rows() == 0 and 'No filter selected' in p.page.inner_text('#empty')
    p.page.click('#lh-clr')
    assert p.rows() == n and p.page.query_selector('#lh-clr') is None
    assert p.page.locator('#dist [aria-pressed=true]').count() == 4, 'Show all turns every tile back on'
    assert p.page.is_hidden('#find'), 'search waits behind the search button in the dock'
    p.page.click('#dk-s')
    p.page.fill('#find', 'beta')
    assert p.rows() == 1
    p.page.fill('#find', 'zzz')
    assert p.page.is_visible('#empty')


def test_hide_and_show_holding(app):
    p = app.start(consent='no', pack=True)
    p.page.click('#h-beta')
    p.page.click('#tb-f')
    p.page.click('[data-hide]')
    p.page.wait_for_timeout(300)
    assert p.rows() == 2 and p.page.is_visible('#hidn')
    p.page.click('#showhid')
    assert p.rows() == 3
    p.page.click('#h-beta')
    p.page.click('#tb-f')
    p.page.click('[data-hide]')
    p.page.go_back()
    p.page.wait_for_timeout(200)
    assert p.page.is_hidden('#hidn')


def test_remove_portfolio_and_remove_all(app):
    p = app.start(consent='no', pack=True)
    p.upload('file', 'portfolio.csv')
    p.page.fill('#r-name', 'Test portfolio')  # same name as the pack portfolio
    p.page.click('[data-save]')
    p.page.wait_for_timeout(300)
    p.page.click('#pfbtn')
    p.page.wait_for_selector('#pfa [data-pfx=add]')  # rare actions live in the portfolio sheet
    p.page.click('[data-pfrm]')
    p.page.click('[data-ok]')
    p.page.wait_for_timeout(300)
    assert p.page.inner_text('#h') == 'Start with your first asset', 'the pack portfolio of the same name must not come back'
    p.upload('pack', 'pack.json')  # a new pack brings its portfolios back
    assert p.rows() == 3
    p.menu()
    p.page.click('[data-page=settings]')
    p.page.click('#o-delall')
    p.page.click('[data-ok]')
    p.page.wait_for_timeout(300)
    p.page.go_back()
    p.page.wait_for_timeout(300)
    assert p.page.is_visible('#onb')


def test_revoke_consent_deletes_positions(app):
    p = app.start(consent='yes', pack=True)
    p.upload('file', 'portfolio.csv')
    p.page.click('[data-save]')
    p.page.wait_for_timeout(300)
    p.menu()
    p.page.click('[data-page=settings]')
    p.page.click('#o-keep')
    p.page.click('[data-ok]')
    p.page.wait_for_timeout(300)
    assert p.page.evaluate("localStorage.getItem('pc-pos')") == '{}'
    assert p.page.is_hidden('#eye')


def test_refresh_prices(app):
    p = app.start(consent='no', pack=True)
    p.page.wait_for_timeout(1500)  # opening refreshes by itself
    assert 'Prices updated' in p.page.inner_text('#s-msg')
    assert p.page.inner_text('#s-px') != 'Not refreshed yet'


def test_navigation_back_stack(app):
    p = app.start(consent='no', pack=True)
    p.menu()
    assert p.page.is_visible('#drawer')
    p.page.click('[data-page=how]')
    assert p.page.is_visible('#howp')
    assert p.page.evaluate("document.querySelectorAll('#howp details.hw').length") >= 5
    p.page.go_back()
    assert p.page.is_hidden('#howp') and p.page.is_visible('#rows')
    p.page.click('#h-alph')
    p.page.click('[data-fix]')
    assert p.page.evaluate('dlg.open')
    p.page.go_back()
    assert not p.page.evaluate('dlg.open') and p.page.is_visible('#view')
    p.page.go_back()
    assert p.page.is_hidden('#view')


def test_defaults_and_layout(app):
    p = app.start(consent='no', pack=True)
    assert p.page.evaluate('document.documentElement.dataset.skin') == 'ice', 'Midnight ice is the default theme'
    assert p.page.eval_on_selector_all('#skin option', 'o => o.map(x => x.value)') == ['ice', 'mint', 'gold']
    assert p.page.is_visible('#dock') and p.page.is_hidden('#menu'), 'the dock holds find, sort, menu and add'
    assert p.page.locator('#rows .spk').count() == p.rows(), 'every row has a sparkline slot'
    assert p.page.evaluate('[app.scrollWidth, app.clientWidth]') == [390, 390], 'no sideways scrolling on a phone'
    rows = p.page.inner_text('#rows')
    assert any(w in rows for w in ('below usual', 'above usual', 'Near its usual price')), 'rows show the price against usual'
    assert 'fit' not in rows.lower(), 'the main list shows valuation only'
    assert 'favourable' not in p.page.content().lower()


def test_accessibility(app):
    p = app.start(consent='no', pack=True)
    assert p.axe() == [], 'list'
    p.page.click('#h-alph')
    assert p.axe() == [], 'holding page'
    p.page.go_back()
    p.menu()
    p.page.click('[data-page=settings]')
    assert p.axe() == [], 'settings'


def test_holding_tabs(app):
    p = app.start(consent='no', pack=True)
    p.page.click('#h-alph')
    p.page.wait_for_timeout(300)
    assert p.page.get_attribute('#tb-c', 'aria-selected') == 'true', 'Chart is the first tab'
    assert p.page.is_visible('#tp-c .plot') and p.page.is_hidden('#tp-f')
    p.page.click('#tb-f')
    assert p.page.is_visible('#tp-f .pm'), 'phase graph on the Fundamentals tab'
    assert 'Step 1' in p.page.inner_text('#tp-f') and p.page.is_hidden('#tp-c')
    p.page.focus('#tb-f')
    p.page.keyboard.press('ArrowLeft')
    assert p.page.get_attribute('#tb-c', 'aria-selected') == 'true', 'arrow keys switch tabs'
    p.page.click('#tb-f')
    p.page.go_back()
    p.page.click('#h-beta')
    assert p.page.get_attribute('#tb-f', 'aria-selected') == 'true', 'the last tab is remembered'


def test_logos_and_initials(app):
    p = app.start(consent='no', pack=True)
    p.page.wait_for_timeout(3500)  # logos are looked up after opening
    src = p.page.get_attribute('#h-alph .lg img', 'src') or ''
    assert 'commons.wikimedia.org' in src, 'Wikidata finds the logo by ISIN'
    assert p.page.query_selector('#h-beta .lg img') is None and p.page.inner_text('#h-beta .lg') == 'BR', 'initials when no source has a logo'
    p.menu()
    p.page.click('[data-page=settings]')
    p.page.click('#o-logo')
    p.page.go_back()
    p.page.wait_for_timeout(300)
    assert p.page.query_selector('.lg img') is None, 'logos can be turned off'


def test_portfolio_title_and_hero(app):
    p = app.start(consent='no', pack=True)
    assert p.page.inner_text('#pfname') == 'Test portfolio', 'the app bar names the open portfolio'
    p.page.click('#pfbtn')
    assert p.page.evaluate('dlg.open') and 'Portfolios' in p.page.inner_text('#dlg-b')
    p.page.keyboard.press('Escape')
    assert 'below usual' in p.page.inner_text('#h-alph') or 'above usual' in p.page.inner_text('#h-alph'), 'rows show how far from usual'
    p.page.click('#h-alph')
    p.page.wait_for_timeout(300)
    hero = p.page.inner_text('#v-b .hero')
    assert 'in 6 months' in hero and ('usual' in hero), 'the holding page opens with price and valuation'


def test_palette_themes_readable(app):
    p = app.start(consent='no', pack=True)
    for skin in ('ice', 'mint', 'gold'):
        p.page.evaluate(f"document.documentElement.dataset.skin='{skin}'")
        assert p.axe() == [], f'theme {skin}'


def test_list_rows_stay_compact(app):
    p = app.start(consent='no', pack=True)
    h = p.page.evaluate("Math.max(...[...document.querySelectorAll('#rows .a')].map(r => r.getBoundingClientRect().height))")
    assert h <= 80, f'a list row is {h}px tall; styles from another screen may be leaking in'
